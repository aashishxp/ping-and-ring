from typing import Literal

from pydantic import BaseModel, Field

IntentCategory = Literal[
    "product",
    "order",
    "returns",
    "policy",
    "human_escalation",
    "general",
    "out_of_context",
]


class IntentClassification(BaseModel):
    """
    Represents the classification of a customer's intent in a customer support interaction.
    """

    intent: IntentCategory = Field(
        description="The primary customer support category, or out_of_context if unrelated to customer support."
    )
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score between 0 and 1.")
    reasoning: str = Field(description="Brief explanation for the classification.")


class HandoffSummary(BaseModel):
    """
    Structured summary of the conversation for handing off to a human agent.
    """

    summary: str = Field(description="Concise summary of the conversation and customer request.")
    escalation_reason: str = Field(description="Why the conversation is being escalated to a human agent.")
    key_points: list[str] = Field(
        default_factory=list,
        description="Important details, IDs, or context from the conversation for the human agent.",
    )
