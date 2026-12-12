from typing import Annotated, Literal, NotRequired, Required

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import Doc, TypedDict
from ping_and_ring.agent.schema import IntentClassification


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
                add_messages,
                Doc(
                    "Complete conversation history between the customer and BareONN AI, "
                    "reduced to recent + summary when chat grows long."
                ),
            ]
        ]

    # 2. Customer Interaction Context
    channel: NotRequired[
        Annotated[
            Literal["chat", "voice"],
            Doc("Channel through which the customer is interacting with BareONN."),
        ]
    ]

    # 3. Intent classification
    intent_classification: NotRequired[
        Annotated[
            IntentClassification,
            Doc("Primary customer support intent with confidence score and reasoning. One of: product, order, returns, policy, escalation, general."),
        ]
    ]
    sub_intent_classification: NotRequired[
        Annotated[
            str,
            Doc("Specific customer request belonging to the selected primary intent."),
        ]
    ]
