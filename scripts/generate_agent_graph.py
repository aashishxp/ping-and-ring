import re

from langchain_core.runnables.graph_mermaid import draw_mermaid_png

from ping_and_ring.agent.graph import PingAndRingAgentGraph
from ping_and_ring.constants import PROJECT_ROOT


def main() -> None:
    """Generate and save the PingAndRingAgentGraph diagram to references/agent_graph.png."""
    project_root = PROJECT_ROOT
    output_dir = project_root / "references"
    output_dir.mkdir(parents=True, exist_ok=True)

    png_path = output_dir / "agent_graph.png"

    graph = PingAndRingAgentGraph().graph.get_graph(xray=True)
    mermaid_syntax = graph.draw_mermaid(
        wrap_label_n_words=5,
        frontmatter_config={
            "config": {
                "flowchart": {
                    "nodeSpacing": 50,
                    "rankSpacing": 60,
                    "diagramPadding": 16,
                    "useMaxWidth": False,
                }
            }
        },
    )
    # Hide verbose tool-list subtitles inside ToolNode boxes so the diagram stays compact and readable.
    mermaid_syntax = re.sub(r"<hr/><small><em>__tools = .*?</em></small>", "", mermaid_syntax)

    draw_mermaid_png(
        mermaid_syntax=mermaid_syntax,
        output_file_path=str(png_path),
        background_color="white",
        padding=24,
    )
    print(f"Saved agent graph to {png_path}")


if __name__ == "__main__":
    main()
