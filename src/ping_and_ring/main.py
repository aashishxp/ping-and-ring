import uuid

from dotenv import load_dotenv
from langchain_core.messages import AIMessage

from ping_and_ring.agent.ping_and_ring_agent import PingAndRingAgent
from ping_and_ring.agent.state import PingAndRingAgentState

# load environment variables
load_dotenv(override=False)


def _print_turn_summary(user_input: str, final_state: PingAndRingAgentState) -> None:
    """Print formatted user and customer support messages with turn metadata."""
    messages = final_state.get("messages", [])
    latest_message = messages[-1] if messages else None
    intent_info = final_state.get("intent_classification", {})
    intent = intent_info.get("intent", "unknown")
    confidence = intent_info.get("confidence")
    reasoning = intent_info.get("reasoning", "N/A")

    print("\n:::::::: user message :::::::::::")
    print(user_input)
    print(f"  Channel    : {final_state.get('channel', 'N/A')}")
    print(f"  Session ID : {final_state.get('session_id', 'N/A')}")
    print(f"  User ID    : {final_state.get('user_id', 'N/A')}")

    print("\n:::::::::: customer support message :::::::::")
    if isinstance(latest_message, AIMessage):
        print(latest_message.content)
    else:
        print(f"(No response generated yet — routed to '{intent}')")

    confidence_str = f"{confidence:.2f}" if isinstance(confidence, (int, float)) else "N/A"
    print(f"  Intent     : {intent}")
    print(f"  Confidence : {confidence_str}")
    print(f"  Reasoning  : {reasoning}")
    print(f"  Escalate   : {final_state.get('escalate_to_human', False)}")
    if "handoff_summary" in final_state:
        print(f"  Handoff    : {final_state['handoff_summary']}")
    print("-" * 60)


def main(agent: PingAndRingAgent, user_input: str) -> PingAndRingAgentState:
    final_state = agent.ask_agent(user_input=user_input)
    return final_state


if __name__ == "__main__":
    # Create a session ID and user ID
    mock_session_id = str(uuid.uuid4())
    mock_user_id = str(uuid.uuid4())

    # Initialize the Ping and Ring agent with the session ID and user ID
    _agent = PingAndRingAgent(session_id=mock_session_id, user_id=mock_user_id)

    while True:
        _user_input = input("Enter a message (or 'exit' to quit): ")
        if _user_input.lower() == "exit":
            break
        _final_state = main(agent=_agent, user_input=_user_input)
        _print_turn_summary(user_input=_user_input, final_state=_final_state)
