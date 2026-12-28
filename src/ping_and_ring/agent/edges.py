from typing import Literal

from ping_and_ring.agent.state import PingAndRingAgentState
from ping_and_ring.config import settings

RouteTarget = Literal["ping_agent", "ring_agent", "human_escalation", "out_of_context"]
_SUPPORT_INTENTS = frozenset({"product", "order", "returns", "policy", "general"})


def route_by_intent(state: PingAndRingAgentState) -> RouteTarget:
    """Route the conversation based on classified customer intent and active channel."""
    intent_classification = state.get("intent_classification")
    if not intent_classification or "intent" not in intent_classification:
        raise ValueError("Cannot route without an intent classification.")

    intent = intent_classification["intent"]
    if intent in ("human_escalation", "out_of_context"):
        return intent
    if intent in _SUPPORT_INTENTS:
        channel = state.get("channel", settings.app_details.defaults.get("channel", "ping"))
        if channel == "ring":
            return "ring_agent"
        if channel == "ping":
            return "ping_agent"
        raise ValueError(f"Unsupported channel for support routing: {channel!r}")
    raise ValueError(f"Unsupported intent for routing: {intent!r}")
