from ping_and_ring.agent.graph import PingAndRingAgentGraph
from ping_and_ring.agent.state import PingAndRingAgentState


class PingAndRingAgent:
    def __init__(self, session_id: str, user_id: str):
        self.session_id = session_id
        self.user_id = user_id
        self.graph = PingAndRingAgentGraph().graph

    def ask_agent(
        self,
        user_input: str,
    ) -> PingAndRingAgentState:
        """Run the Ping and Ring agent with the given session ID and user input."""
        initial_state = {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "messages": [{"role": "human", "content": user_input}],
        }
        config = {
            "configurable": {
                "thread_id": self.session_id,
            }
        }

        final_state = self.graph.invoke(initial_state, config=config)

        return final_state
