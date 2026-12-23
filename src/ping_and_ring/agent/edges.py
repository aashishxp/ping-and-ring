from ping_and_ring.agent.schema import IntentCategory
from ping_and_ring.agent.state import PingAndRingAgentState


def route_by_intent(state: PingAndRingAgentState) -> IntentCategory:
    """Route the conversation based on the classified customer intent."""
    intent_classification = state.get("intent_classification")
    if not intent_classification or "intent" not in intent_classification:
        raise ValueError("Cannot route without an intent classification.")
    return intent_classification["intent"]
