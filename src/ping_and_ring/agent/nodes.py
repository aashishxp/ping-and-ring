from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser

from ping_and_ring.agent.prompts.system_prompts import (
    HANDOFF_SUMMARIZER,
    INTENT_CLASSIFIER,
    OUT_OF_CONTEXT_RESPONDER,
    SUPPORT_RESPONDER,
)
from ping_and_ring.agent.schema import HandoffSummary, IntentClassification
from ping_and_ring.agent.state import PingAndRingAgentState
from ping_and_ring.agent.tools import (
    calculate_order_quote,
    cancel_order_pre_dispatch,
    check_payment_status,
    check_refund_status,
    create_support_ticket,
    escalate_to_human_agent,
    initiate_return_or_claim,
    lookup_order_status,
    lookup_product_or_bundle,
    search_knowledge_base,
    update_order_address_or_phone,
    verify_customer_tier1,
    verify_customer_tier2,
)
from ping_and_ring.config import settings

SHARED_SUPPORT_TOOLS = [
    search_knowledge_base,
    lookup_product_or_bundle,
    calculate_order_quote,
    verify_customer_tier1,
    verify_customer_tier2,
    lookup_order_status,
    cancel_order_pre_dispatch,
    update_order_address_or_phone,
    initiate_return_or_claim,
    check_refund_status,
    check_payment_status,
    create_support_ticket,
    escalate_to_human_agent,
]


class IntentClassifier:
    def __init__(self):
        self.llm = settings.task_llm_mapping.get("classify_intent", settings.fast_llm)
        self.max_prior_messages: int = settings.task_configs.get("classify_intent", {}).get("max_prior_messages", 6)

    @staticmethod
    def _build_classification_input(messages: list[Any], max_prior_messages: int) -> HumanMessage:
        """Build a context-aware classification prompt from recent conversation turns and the latest message."""
        latest_message = messages[-1]
        latest_content = getattr(latest_message, "content", str(latest_message))

        prior_lines: list[str] = []
        for message in messages[:-1]:
            msg_type = getattr(message, "type", None)
            if msg_type not in ("human", "ai"):
                continue
            content = getattr(message, "content", "")
            if not content:
                continue
            role = "Customer" if msg_type == "human" else "Assistant"
            prior_lines.append(f"{role}: {content}")

        recent_prior = prior_lines[-max_prior_messages:]
        if not recent_prior:
            return HumanMessage(content=latest_content)

        context_block = "\n".join(recent_prior)
        return HumanMessage(
            content=f"Recent conversation:\n{context_block}\n\nLatest customer message:\n{latest_content}"
        )

    async def classify_intent(
        self,
        state: PingAndRingAgentState,
    ) -> dict:
        """Classify the latest customer message using recent conversation context and update the agent state."""
        messages = state.get("messages", [])
        if not messages:
            raise ValueError("Cannot classify intent without a human message.")

        classification_input = self._build_classification_input(messages, max_prior_messages=self.max_prior_messages)
        structured_llm = self.llm.with_structured_output(IntentClassification)

        intent_classification = await structured_llm.ainvoke(
            [
                SystemMessage(content=INTENT_CLASSIFIER),
                classification_input,
            ]
        )

        if not isinstance(intent_classification, IntentClassification):
            raise TypeError("The intent classifier returned an unexpected output type.")

        return {"intent_classification": intent_classification.model_dump()}


class OutOfContextHandler:
    def __init__(self):
        self.llm = settings.task_llm_mapping.get("out_of_context", settings.fast_llm)

    async def handle_out_of_context(
        self,
        state: PingAndRingAgentState,
    ) -> dict:
        """Draft a polite out-of-context response using a standard fast LLM chain with StrOutputParser."""
        latest_message = state["messages"][-1]
        if latest_message is None:
            raise ValueError("Cannot respond to an out-of-context turn without a human message.")

        channel = state.get("channel", settings.app_details.defaults.get("channel", "ping"))
        system_prompt = OUT_OF_CONTEXT_RESPONDER.format(channel=channel)

        chain = self.llm | StrOutputParser()
        response_text = await chain.ainvoke(
            [
                SystemMessage(content=system_prompt),
                latest_message,
            ]
        )

        return {"messages": [AIMessage(content=response_text)]}


class EscalationHandler:
    def __init__(self):
        self.llm = settings.task_llm_mapping.get("human_escalation", settings.fast_llm)

    @staticmethod
    def _format_conversation(messages: list) -> str:
        """Format conversation messages into a plain-text transcript for summarization."""
        lines = []
        for message in messages:
            msg_type = getattr(message, "type", None)
            content = getattr(message, "content", "")
            if msg_type == "human":
                if content:
                    lines.append(f"Customer: {content}")
            elif msg_type == "ai":
                if content:
                    lines.append(f"Assistant: {content}")
            elif msg_type == "tool":
                tool_name = getattr(message, "name", None) or "tool"
                if content:
                    lines.append(f"Tool ({tool_name}): {content}")
            elif content:
                lines.append(f"Message: {content}")
        return "\n".join(lines)

    async def handle_escalation(
        self,
        state: PingAndRingAgentState,
    ) -> dict:
        """Create a handoff summary from the conversation, flag escalation, and reply to the customer."""
        messages = state.get("messages", [])
        if not messages:
            raise ValueError("Cannot escalate without conversation messages.")

        transcript = self._format_conversation(messages)
        structured_llm = self.llm.with_structured_output(HandoffSummary)
        handoff_summary = await structured_llm.ainvoke(
            [
                SystemMessage(content=HANDOFF_SUMMARIZER),
                HumanMessage(content=f"Conversation history:\n{transcript}"),
            ]
        )

        if not isinstance(handoff_summary, HandoffSummary):
            raise TypeError("The escalation handoff summarizer returned an unexpected output type.")

        response_text = (
            "A human agent will connect with you during our working hours. "
            "I'll pass on the context of our conversation to the human agent so you won't have to repeat yourself."
        )

        return {
            "escalate_to_human": True,
            "escalation_priority": handoff_summary.priority,
            "handoff_summary": handoff_summary.model_dump(),
            "messages": [AIMessage(content=response_text)],
        }


class SupportResponder:
    """Tool-enabled responder for support_related intents across ping and ring channels."""

    def __init__(self, task_name: str = "ping_agent", extra_tools: list[Any] | None = None):
        self.llm = settings.task_llm_mapping.get(task_name, settings.fast_llm)
        self.tools = [*SHARED_SUPPORT_TOOLS, *(extra_tools or [])]
        self.llm_with_tools = self.llm.bind_tools(self.tools)

    @staticmethod
    def _format_handoff_context(state: dict[str, Any], channel: str) -> str:
        """Format channel-transfer handoff context for the receiving sub-agent when applicable."""
        handoff = state.get("handoff_summary")
        if not isinstance(handoff, dict) or handoff.get("to_channel") != channel:
            return ""

        key_points = ", ".join(handoff.get("key_points") or []) or "None"
        order_id = handoff.get("order_id") or "None"
        return (
            "\n    Channel Handoff Context (transferred from "
            f"{handoff.get('from_channel', 'other')}):\n"
            f"    - Reason: {handoff.get('reason', '')}\n"
            f"    - Summary: {handoff.get('summary', '')}\n"
            f"    - Key Points: {key_points}\n"
            f"    - Verification Tier: {handoff.get('verification_tier', 0)} | Order ID: {order_id}\n"
        )

    async def respond(self, state: dict[str, Any]) -> dict[str, Any]:
        """Generate a grounded support response or tool call using channel-appropriate formatting."""
        messages = state.get("messages", [])
        if not messages:
            raise ValueError("Cannot generate a support response without conversation messages.")

        channel = state.get("channel", settings.app_details.defaults.get("channel", "ping"))
        intent = (state.get("intent_classification") or {}).get("intent", "general")
        verification_tier = (state.get("verification") or {}).get("tier", 0)
        handoff_context = self._format_handoff_context(state, channel)
        system_prompt = SUPPORT_RESPONDER.format(
            channel=channel,
            intent=intent,
            verification_tier=verification_tier,
            handoff_context=handoff_context,
        )

        response = await self.llm_with_tools.ainvoke(
            [
                SystemMessage(content=system_prompt),
                *messages,
            ]
        )
        return {"messages": [response]}
