from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser

from ping_and_ring.agent.prompts.system_prompts import (
    HANDOFF_SUMMARIZER,
    INTENT_CLASSIFIER,
    OUT_OF_CONTEXT_RESPONDER,
)
from ping_and_ring.agent.schema import HandoffSummary, IntentClassification
from ping_and_ring.agent.state import PingAndRingAgentState
from ping_and_ring.config import settings


class IntentClassifier:
    def __init__(self):
        self.llm = settings.task_llm_mapping.get("classify_intent", settings.fast_llm)

    def classify_intent(
        self,
        state: PingAndRingAgentState,
    ) -> dict:
        """Classify the latest customer message and update the agent state."""
        # Get the latest human message from the agent state
        latest_message = state["messages"][-1]
        if latest_message is None:
            raise ValueError("Cannot classify intent without a human message.")

        # llm with structured output for intent classification
        structured_llm = self.llm.with_structured_output(IntentClassification)

        # Classify the intent of the latest message using the structured LLM
        intent_classification = structured_llm.invoke(
            [
                SystemMessage(content=INTENT_CLASSIFIER),
                latest_message,
            ]
        )

        if not isinstance(intent_classification, IntentClassification):
            raise TypeError("The intent classifier returned an unexpected output type.")

        return {"intent_classification": intent_classification.model_dump()}


class OutOfContextHandler:
    def __init__(self):
        self.llm = settings.task_llm_mapping.get("out_of_context", settings.fast_llm)

    def handle_out_of_context(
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
        response_text = chain.invoke(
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
            role = "Customer" if getattr(message, "type", None) == "human" else "Assistant"
            content = getattr(message, "content", str(message))
            lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def handle_escalation(
        self,
        state: PingAndRingAgentState,
    ) -> dict:
        """Create a handoff summary from the conversation, flag escalation, and reply to the customer."""
        messages = state.get("messages", [])
        if not messages:
            raise ValueError("Cannot escalate without conversation messages.")

        transcript = self._format_conversation(messages)
        structured_llm = self.llm.with_structured_output(HandoffSummary)
        handoff_summary = structured_llm.invoke(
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
            "handoff_summary": handoff_summary.model_dump(),
            "messages": [AIMessage(content=response_text)],
        }
