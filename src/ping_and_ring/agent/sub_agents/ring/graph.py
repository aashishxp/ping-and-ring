from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from ping_and_ring.agent.nodes import SupportResponder
from ping_and_ring.agent.sub_agents.ring.state import RingAgentState
from ping_and_ring.agent.sub_agents.ring.tools import RING_TOOLS, get_ring_tools


class RingSubAgentGraph:
    """Compiled LangGraph subgraph for handling support_related turns on the ring channel."""

    def __init__(self):
        self.graph_builder = StateGraph(RingAgentState)
        self.responder = SupportResponder(task_name="ring_agent", extra_tools=RING_TOOLS)
        self.tools = get_ring_tools()
        self.add_nodes()
        self.add_edges()
        self.graph = self.graph_builder.compile().with_config(tags=["sub_agent:ring"])

    def add_nodes(self) -> None:
        self.graph_builder.add_node("ring_responder", self.responder.respond)
        self.graph_builder.add_node("ring_tools", ToolNode(self.tools))

    def add_edges(self) -> None:
        self.graph_builder.add_edge(START, "ring_responder")
        self.graph_builder.add_conditional_edges(
            "ring_responder",
            tools_condition,
            {
                "tools": "ring_tools",
                END: END,
            },
        )
        self.graph_builder.add_edge("ring_tools", "ring_responder")
