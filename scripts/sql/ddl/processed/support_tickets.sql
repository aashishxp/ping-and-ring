-- BareONN customer support escalation tickets (`processed.support_tickets`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.support_tickets (
    ticket_id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES processed.users (user_id),
    order_id TEXT REFERENCES processed.orders (order_id),
    priority TEXT NOT NULL,                     -- P1, P2, P3
    target_desk TEXT NOT NULL,                  -- Safety_OnCall_24x7, Finance, Logistics, Human_Support, Sales_Bulk
    verification_tier INT NOT NULL DEFAULT 0 CHECK (verification_tier IN (0, 1, 2)),
    channel TEXT NOT NULL DEFAULT 'ping',       -- ping, ring
    status TEXT NOT NULL DEFAULT 'Open',        -- Open, In Progress, Resolved, Closed
    sla_text TEXT NOT NULL,
    handoff_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for ticket triage by customer, priority, desk, and open status
CREATE INDEX IF NOT EXISTS idx_support_tickets_user_id ON processed.support_tickets (user_id);
CREATE INDEX IF NOT EXISTS idx_support_tickets_order_id ON processed.support_tickets (order_id);
CREATE INDEX IF NOT EXISTS idx_support_tickets_priority_status ON processed.support_tickets (priority, status);
CREATE INDEX IF NOT EXISTS idx_support_tickets_target_desk ON processed.support_tickets (target_desk);

-- Table & column descriptions
COMMENT ON TABLE processed.support_tickets IS 'Human escalation and priority support tickets (TKT-XXXXX) with P1/P2/P3 routing and warm-handoff payloads.';
COMMENT ON COLUMN processed.support_tickets.ticket_id IS 'Customer-facing Ticket ID in TKT-XXXXX format.';
COMMENT ON COLUMN processed.support_tickets.user_id IS 'Optional foreign key referencing processed.users(user_id) when customer is identified.';
COMMENT ON COLUMN processed.support_tickets.order_id IS 'Optional foreign key referencing processed.orders(order_id) when order-related.';
COMMENT ON COLUMN processed.support_tickets.priority IS 'Escalation priority level: P1 (Critical Safety), P2 (Financial/Logistics Exception), or P3 (Human Request/Fallback/Bulk).';
COMMENT ON COLUMN processed.support_tickets.target_desk IS 'Assigned human desk: Safety_OnCall_24x7, Finance, Logistics, Human_Support, or Sales_Bulk.';
COMMENT ON COLUMN processed.support_tickets.verification_tier IS 'Highest customer verification tier completed before escalation (0, 1, or 2).';
COMMENT ON COLUMN processed.support_tickets.channel IS 'Channel on which the ticket was created: ping (text chat) or ring (voice call).';
COMMENT ON COLUMN processed.support_tickets.status IS 'Ticket lifecycle status: Open, In Progress, Resolved, or Closed.';
COMMENT ON COLUMN processed.support_tickets.sla_text IS 'Applicable response SLA per Doc 06 (e.g., < 2 hours for P1, 4 business hours for P2, next business day 11:00 AM IST after hours).';
COMMENT ON COLUMN processed.support_tickets.handoff_summary IS 'Structured warm-handoff JSONB payload (summary, escalation_reason, key_points, batch/UTR/AWB).';
COMMENT ON COLUMN processed.support_tickets.created_at IS 'Timestamp when the support ticket was created.';
COMMENT ON COLUMN processed.support_tickets.updated_at IS 'Timestamp when the support ticket was last updated.';
