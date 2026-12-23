from typing import Literal

from ping_and_ring.agent.state import PingAndRingAgentState

RouteTarget = Literal["support_related", "human_escalation", "out_of_context"]
_SUPPORT_INTENTS = frozenset({"product", "order", "returns", "policy", "general"})


def route_by_intent(state: PingAndRingAgentState) -> RouteTarget:
    """Route the conversation based on the classified customer intent."""
    intent_classification = state.get("intent_classification")
    if not intent_classification or "intent" not in intent_classification:
        raise ValueError("Cannot route without an intent classification.")

    intent = intent_classification["intent"]
    if intent in ("human_escalation", "out_of_context"):
        return intent
    if intent in _SUPPORT_INTENTS:
        return "support_related"
    raise ValueError(f"Unsupported intent for routing: {intent!r}")
