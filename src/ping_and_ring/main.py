import uuid

from ping_and_ring.agent.ping_and_ring_agent import PingAndRingAgent
from ping_and_ring.agent.state import PingAndRingAgentState


def main(agent: PingAndRingAgent, user_input: str) -> PingAndRingAgentState:
    final_state = agent.ask_agent(user_input=user_input)
    return final_state


if __name__ == "__main__":
    # Create a mock session ID and user ID for testing
    mock_session_id = str(uuid.uuid4())
    mock_user_id = str(uuid.uuid4())

    # Initialize the Ping and Ring agent with the mock session ID and user ID
    agent = PingAndRingAgent(session_id=mock_session_id, user_id=mock_user_id)

    while True:
        user_input = input("Enter a message (or 'exit' to quit): ")
        if user_input.lower() == "exit":
            break
        final_state = main(agent=agent, user_input=user_input)
        print("Final State:", final_state)
        print("------------------------------------------------------------")
