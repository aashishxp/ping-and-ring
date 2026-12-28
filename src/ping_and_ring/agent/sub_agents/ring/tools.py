from typing import Annotated, Any

from langchain_core.tools import InjectedToolCallId, tool
from langgraph.types import Command

from ping_and_ring.agent.nodes import SHARED_SUPPORT_TOOLS
from ping_and_ring.agent.tools import build_channel_transfer_command


@tool
def transfer_to_ping(
    reason: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Transfer the active customer support conversation from ring (voice call) to ping (text chat).

    Use this when the customer asks to switch to text chat or needs written details like order breakdowns or SKUs.
    """
    return build_channel_transfer_command(
        target_channel="ping",
        reason=reason,
        tool_call_id=tool_call_id,
    )


# Dedicated tools for the ring (voice call) sub-agent.
RING_TOOLS: list[Any] = [transfer_to_ping]


def get_ring_tools() -> list[Any]:
    """Return shared support tools combined with ring-specific tools."""
    return [*SHARED_SUPPORT_TOOLS, *RING_TOOLS]
