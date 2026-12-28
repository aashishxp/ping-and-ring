from typing import Annotated, Literal, NotRequired, Required

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import Doc, TypedDict


class PingAndRingAgentState(TypedDict, total=False):
    """
    Represents the state of a customer support interaction with BareONN's ping-and-ring Agent.
    """

    # 1. Session & User Information
    session_id: Required[
        Annotated[
            str,
            Doc("Unique identifier for the current session of the customer interaction."),
        ]
    ]
    user_id: Annotated[
        str,
        Doc("Unique identifier for the customer interacting with BareONN AI."),
    ]
    messages: Required[
        Annotated[
            list[AnyMessage],
            Doc(
                "Complete conversation history between the customer and BareONN AI, "
                "reduced to recent + summary when chat grows long."
            ),
            add_messages,
        ]
    ]

    # 2. Customer Interaction Context
    channel: NotRequired[
        Annotated[
            Literal["ping", "ring"],
            Doc("Channel through which the customer is interacting with BareONN - ping: chat, ring: voice]"),
        ]
    ]
    escalate_to_human: NotRequired[
        Annotated[
            bool,
            Doc("Indicates whether the request should be escalated to a human agent."),
        ]
    ]
    escalation_priority: NotRequired[
        Annotated[
            Literal["P1", "P2", "P3"],
            Doc("Escalation priority level: P1 (Critical Safety), P2 (Financial/Logistics), or P3 (General/Bulk)."),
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
            Doc(
                "Primary customer support intent with confidence score and reasoning. "
                "One of: product, order, returns, policy, human_escalation, general, out_of_context."
            ),
        ]
    ]
