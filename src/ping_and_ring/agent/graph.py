from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from ping_and_ring.agent.edges import route_by_intent
from ping_and_ring.agent.nodes import EscalationHandler, IntentClassifier, OutOfContextHandler
from ping_and_ring.agent.state import PingAndRingAgentState
from ping_and_ring.agent.sub_agents.ping.graph import PingSubAgentGraph
from ping_and_ring.agent.sub_agents.ring.graph import RingSubAgentGraph


class PingAndRingAgentGraph:
    def __init__(self, use_checkpointer: bool = True):
        self.graph_builder = StateGraph(PingAndRingAgentState)
        self.checkpointer = InMemorySaver() if use_checkpointer else None
        self.add_nodes()
        self.add_edges()
        self.graph = self.compile_graph()

    def add_nodes(self):
        self.graph_builder.add_node("intent_classification", IntentClassifier().classify_intent)
        self.graph_builder.add_node("human_escalation", EscalationHandler().handle_escalation)
        self.graph_builder.add_node("out_of_context", OutOfContextHandler().handle_out_of_context)
        self.graph_builder.add_node(
            "ping_agent",
            PingSubAgentGraph().graph,
            destinations={
                "ring_agent": "transfer_to_ring",
                "human_escalation": "escalate",
                END: "end",
            },
        )
        self.graph_builder.add_node(
            "ring_agent",
            RingSubAgentGraph().graph,
            destinations={
                "ping_agent": "transfer_to_ping",
                "human_escalation": "escalate",
                END: "end",
            },
        )

    def add_edges(self):
        self.graph_builder.add_edge(START, "intent_classification")
        self.graph_builder.add_conditional_edges(
            "intent_classification",
            route_by_intent,
            {
                "ping_agent": "ping_agent",
                "ring_agent": "ring_agent",
                "human_escalation": "human_escalation",
                "out_of_context": "out_of_context",
            },
        )
        self.graph_builder.add_edge("human_escalation", END)
        self.graph_builder.add_edge("out_of_context", END)

    def compile_graph(self):
        return self.graph_builder.compile(checkpointer=self.checkpointer)
