from typing import Any, Literal

from ping_and_ring.agent.graph import PingAndRingAgentGraph
from ping_and_ring.agent.state import PingAndRingAgentState
from ping_and_ring.config import settings


class PingAndRingAgent:
    def __init__(self, session_id: str, user_id: str):
        self.session_id = session_id
        self.user_id = user_id
        self.graph = PingAndRingAgentGraph().graph

    async def ask_agent(
        self,
        user_input: str,
        channel: Literal["ping", "ring"] | None = None,
    ) -> PingAndRingAgentState:
        """Run the Ping and Ring agent asynchronously, preserving checkpointed channel across turns."""
        config = {
            "run_name": settings.app_details.name,
            "tags": settings.app_details.tags,
            "metadata": {
                "session_id": self.session_id,
                "user_id": self.user_id,
            },
            "configurable": {
                "thread_id": self.session_id,
            },
        }

        existing_state = await self.graph.aget_state(config)
        existing_values = existing_state.values if existing_state else {}

        input_state: dict[str, Any] = {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "messages": [{"role": "human", "content": user_input}],
        }

        if channel is not None:
            input_state["channel"] = channel
        elif "channel" not in existing_values:
            input_state["channel"] = settings.app_details.defaults.get("channel", "ping")

        if "escalate_to_human" not in existing_values:
            input_state["escalate_to_human"] = settings.app_details.defaults.get("escalate_to_human", False)

        final_state = await self.graph.ainvoke(input_state, config=config)

        return final_state
