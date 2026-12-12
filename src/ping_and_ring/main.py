import uuid
from ping_and_ring.agent.ping_and_ring_agent import agent

def main(
    session_id: str,
    user_id: str,
):
    while True:
        user_input = input("Enter a message (or 'exit' to quit): ")
        if user_input.lower() == "exit":
            break

        final_state = agent(
            session_id=session_id,
            user_id=user_id,
            user_input=user_input
        )
        print("Final State:", final_state)
        print("\n---\n")


if __name__ == "__main__":
    mock_session_id = str(uuid.uuid4())
    mock_user_id = str(uuid.uuid4())
    main(mock_session_id, mock_user_id)