from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field

IntentCategory = Literal[
    "product",
    "order",
    "returns",
    "policy",
    "human_escalation",
    "general",
    "out_of_context",
]

VerificationTier = Literal[0, 1, 2]
ChannelType = Literal["ping", "ring"]
IndianMobile = Annotated[str, Field(pattern=r"^[6-9]\d{9}$")]

EscalationPriority = Literal["P1", "P2", "P3"]
EscalationDesk = Literal[
    "Safety_OnCall_24x7",
    "Finance",
    "Logistics",
    "Human_Support",
    "Sales_Bulk",
]


class CustomerVerification(BaseModel):
    """Tracks the customer's current verification tier and verified identifiers (Doc 06)."""

    tier: VerificationTier = Field(
        default=0,
        description="Current verification tier: 0 (Public/General), 1 (Order Lookup), 2 (Account/Order Action).",
    )
    verified_user_id: str | None = Field(
        default=None,
        description="Verified customer user_id (e.g., USR-1001) once matched.",
    )
    verified_order_id: str | None = Field(
        default=None,
        description="Verified Order ID (e.g., BO-104521) once matched.",
    )
    phone: IndianMobile | None = Field(
        default=None,
        description="Verified 10-digit registered mobile number.",
    )
    email: EmailStr | None = Field(
        default=None,
        description="Verified registered email address.",
    )
    failed_attempts: int = Field(
        default=0,
        ge=0,
        description="Consecutive failed verification attempts; 2 consecutive failures trigger lockout.",
    )
    is_locked_out: bool = Field(
        default=False,
        description="TRUE after 2 consecutive failed verification attempts.",
    )
    otp_verified: bool = Field(
        default=False,
        description="TRUE when a 4-digit SMS OTP has been verified for unregistered telephony callers.",
    )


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

    priority: EscalationPriority = Field(
        default="P3",
        description="Escalation priority: P1 (Critical Safety), P2 (Financial/Legal or Logistics Exception), P3 (Human Request/Fallback/Bulk).",
    )
    target_desk: EscalationDesk = Field(
        default="Human_Support",
        description="Target human desk: Safety_OnCall_24x7, Finance, Logistics, Human_Support, or Sales_Bulk.",
    )
    verification_tier: VerificationTier = Field(
        default=0,
        description="Highest customer verification tier completed so far (0, 1, or 2).",
    )
    order_id: str | None = Field(
        default=None,
        description="Order ID (BO-XXXXXX) if mentioned or verified during the conversation.",
    )
    sla: str = Field(
        default="Immediate transfer during live hours (Mon-Sat 9 AM - 8 PM IST) or by 11:00 AM IST next business day",
        description="Applicable response SLA based on priority and operating hours.",
    )
    summary: str = Field(description="Concise summary of the conversation and customer request.")
    escalation_reason: str = Field(description="Why the conversation is being escalated to a human agent.")
    key_points: list[str] = Field(
        default_factory=list,
        description="Important details, IDs (batch code, UTR, AWB), or context from the conversation for the human agent.",
    )


class ChannelHandoffSummary(BaseModel):
    """Structured context passed between ping (text chat) and ring (voice call) sub-agents."""

    from_channel: ChannelType = Field(description="Originating AI channel ('ping' or 'ring').")
    to_channel: ChannelType = Field(description="Target AI channel ('ping' or 'ring').")
    reason: str = Field(description="Why the conversation is transferring to the target channel.")
    summary: str = Field(description="Concise summary of the conversation and what the customer needs next.")
    key_points: list[str] = Field(
        default_factory=list,
        description="Important details, SKUs, or context to preserve across the channel switch.",
    )
    verification_tier: VerificationTier = Field(
        default=0,
        description="Highest customer verification tier completed so far (0, 1, or 2).",
    )
    order_id: str | None = Field(
        default=None,
        description="Verified or active Order ID (BO-XXXXXX) if known.",
    )
