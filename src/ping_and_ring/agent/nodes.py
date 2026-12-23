from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser

from ping_and_ring.agent.prompts.system_prompts import INTENT_CLASSIFIER, OUT_OF_CONTEXT_RESPONDER
from ping_and_ring.agent.schema import IntentClassification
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
