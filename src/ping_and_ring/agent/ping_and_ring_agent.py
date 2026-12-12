from ping_and_ring.agent.graph import PingAndRingAgentGraph


def agent(
    session_id: str,
    user_id: str,
    user_input: str,
) -> dict:
    """Run the Ping and Ring agent with the given session ID and user input."""
    graph = PingAndRingAgentGraph().graph

    initial_state = {
        "session_id": session_id,
        "user_id": user_id,
        "messages": [
            {
                "role": "human",
                "content": user_input
            }
        ],
    }
    config = {
        "configurable": {
            "thread_id": session_id,
        }
    }

    final_state = graph.invoke(initial_state, config=config)
    
    return final_state