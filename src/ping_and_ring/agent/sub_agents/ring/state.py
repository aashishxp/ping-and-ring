from typing import Annotated, Literal, NotRequired, Required

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import Doc, TypedDict


class RingAgentState(TypedDict, total=False):
    """State for the ring (voice call) support sub-agent.

    LangGraph only auto-wires keys between `PingAndRingAgentState` and a subgraph
    when those keys are explicitly declared in the subgraph's state schema. Each
    shared field below is kept here for a specific reason:
    - `session_id`: Keeps the single session identifier accessible to sub-agent
      nodes and tools for unified logging/tracing across channels.
    - `user_id`: Allows customer-scoped tools (e.g., order/account lookups) to
      identify the customer without reading parent-only state.
    - `messages`: Required conversation history (with `add_messages`) so the
      responder and tools can read context and append turns back to the parent.
    - `channel`: Keeps the active channel (`ping` vs `ring`) available for
      channel-appropriate formatting and transfer decisions.
    - `handoff_summary`: Carries structured handoff context across `ping <-> ring`
      channel switches and toward human escalation.
    - `intent_classification`: Supplies the parent classifier's intent metadata
      so the responder can tailor its prompt and tool usage.

    Add ring-specific fields here as needed.
    """

    # 1. Session & User Information
    session_id: Required[
        Annotated[
            str,
            Doc("Unique identifier for the current session of the customer interaction."),
        ]
    ]
    user_id: NotRequired[
        Annotated[
            str,
            Doc("Unique identifier for the customer interacting with BareONN AI."),
        ]
    ]
    messages: Required[
        Annotated[
            list[AnyMessage],
            Doc("Conversation history shared with the parent agent."),
            add_messages,
        ]
    ]

    # 2. Customer Interaction Context
    channel: NotRequired[
        Annotated[
            Literal["ping", "ring"],
            Doc("Active interaction channel."),
        ]
    ]
    verification: NotRequired[
        Annotated[
            dict,
            Doc("Customer verification state serialized from CustomerVerification.model_dump()."),
        ]
    ]
    handoff_summary: NotRequired[
        Annotated[
            dict,
            Doc("Contextual information for handoff: ping -> ring -> human agent, if handoff is needed."),
        ]
    ]

    # 3. Intent classification
    intent_classification: NotRequired[
        Annotated[
            dict,
            Doc("Classified intent metadata from the parent intent classifier."),
        ]
    ]
