from pathlib import Path

from ping_and_ring.agent.graph import PingAndRingAgentGraph
from ping_and_ring.constants import PROJECT_ROOT


def main() -> None:
    """Generate and save the PingAndRingAgentGraph diagram to references/agent_graph.png."""
    project_root = PROJECT_ROOT
    output_path = project_root / "references" / "agent_graph.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    graph = PingAndRingAgentGraph().graph.get_graph()
    graph.draw_mermaid_png(output_file_path=str(output_path))
    print(f"Saved agent graph to {output_path}")


if __name__ == "__main__":
    main()
