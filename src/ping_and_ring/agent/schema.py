from typing import Literal
from pydantic import BaseModel, Field

class IntentClassification(BaseModel):
    """
    Represents the classification of a customer's intent in a customer support interaction.
    """
    intent: Literal["product", "order", "returns", "policy", "escalation", "general"] = Field(
        description="The primary customer support category."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0 and 1."
    )
    reasoning: str = Field(
        description="Brief explanation for the classification."
    )