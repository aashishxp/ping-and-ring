from typing import Annotated, Any

from langchain_core.tools import InjectedToolCallId, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from ping_and_ring.agent.nodes import SHARED_SUPPORT_TOOLS
from ping_and_ring.agent.tools import build_channel_transfer_command


@tool
def transfer_to_ring(
    reason: str,
    summary: str,
    state: Annotated[dict[str, Any], InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    key_points: list[str] | None = None,
) -> Command:
    """Transfer the active customer support conversation from ping (text chat) to ring (voice call).

    Use this when the customer asks to switch to a voice call or prefers speaking over the phone.
    Provide a concise ``summary`` and ``key_points`` so the voice agent can continue seamlessly.
    """
    return build_channel_transfer_command(
        target_channel="ring",
        reason=reason,
        summary=summary,
        key_points=key_points,
        state=state,
        tool_call_id=tool_call_id,
    )


# Dedicated tools for the ping (text chat) sub-agent.
PING_TOOLS: list[Any] = [transfer_to_ring]


def get_ping_tools() -> list[Any]:
    """Return shared support tools combined with ping-specific tools."""
    return [*SHARED_SUPPORT_TOOLS, *PING_TOOLS]
