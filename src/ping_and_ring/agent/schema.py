from typing import Literal

from pydantic import BaseModel, Field

IntentCategory = Literal[
    "product",
    "order",
    "returns",
    "policy",
    "escalation",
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
