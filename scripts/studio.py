"""LangGraph Studio entrypoint (`langgraph dev`)."""

from ping_and_ring.agent.graph import PingAndRingAgentGraph

# Compiled graph without a custom checkpointer; LangGraph Studio provides its own persistence.
graph = PingAndRingAgentGraph(use_checkpointer=False).graph
