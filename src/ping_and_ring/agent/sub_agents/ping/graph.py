from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from ping_and_ring.agent.nodes import SupportResponder
from ping_and_ring.agent.sub_agents.ping.state import PingAgentState
from ping_and_ring.agent.sub_agents.ping.tools import PING_TOOLS, get_ping_tools


class PingSubAgentGraph:
    """Compiled LangGraph subgraph for handling support_related turns on the ping channel."""

    def __init__(self):
        self.graph_builder = StateGraph(PingAgentState)
        self.responder = SupportResponder(task_name="ping_agent", extra_tools=PING_TOOLS)
        self.tools = get_ping_tools()
        self.add_nodes()
        self.add_edges()
        self.graph = self.graph_builder.compile().with_config(tags=["sub_agent:ping"])

    def add_nodes(self) -> None:
        self.graph_builder.add_node("ping_responder", self.responder.respond)
        self.graph_builder.add_node("ping_tools", ToolNode(self.tools))

    def add_edges(self) -> None:
        self.graph_builder.add_edge(START, "ping_responder")
        self.graph_builder.add_conditional_edges(
            "ping_responder",
            tools_condition,
            {
                "tools": "ping_tools",
                END: END,
            },
        )
        self.graph_builder.add_edge("ping_tools", "ping_responder")
