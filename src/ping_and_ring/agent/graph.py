from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from ping_and_ring.agent.edges import route_by_intent
from ping_and_ring.agent.nodes import EscalationHandler, IntentClassifier, OutOfContextHandler
from ping_and_ring.agent.state import PingAndRingAgentState


class PingAndRingAgentGraph:
    def __init__(self):
        self.graph_builder = StateGraph(PingAndRingAgentState)
        self.checkpointer = InMemorySaver()
        self.add_nodes()
        self.add_edges()
        self.graph = self.compile_graph()

    def add_nodes(self):
        self.graph_builder.add_node("intent_classification", IntentClassifier().classify_intent)
        self.graph_builder.add_node("escalation", EscalationHandler().handle_escalation)
        self.graph_builder.add_node("out_of_context", OutOfContextHandler().handle_out_of_context)

    def add_edges(self):
        self.graph_builder.add_edge(START, "intent_classification")
        self.graph_builder.add_conditional_edges(
            "intent_classification",
            route_by_intent,
            {
                "product": END,
                "order": END,
                "returns": END,
                "policy": END,
                "escalation": "escalation",
                "general": END,
                "out_of_context": "out_of_context",
            },
        )
        self.graph_builder.add_edge("escalation", END)
        self.graph_builder.add_edge("out_of_context", END)

    def compile_graph(self):
        return self.graph_builder.compile(checkpointer=self.checkpointer)
