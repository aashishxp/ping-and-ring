"""Generate overview/detailed agent graph PNGs and sync the Mermaid diagram in README.md."""

import re
from pathlib import Path

from langchain_core.runnables.graph_mermaid import draw_mermaid_png

from ping_and_ring.agent.graph import PingAndRingAgentGraph
from ping_and_ring.constants import PROJECT_ROOT

README_OVERVIEW_START = "<!-- AGENT_GRAPH_START -->"
README_OVERVIEW_END = "<!-- AGENT_GRAPH_END -->"
README_DETAILED_START = "<!-- AGENT_GRAPH_DETAILED_START -->"
README_DETAILED_END = "<!-- AGENT_GRAPH_DETAILED_END -->"


def _clean_mermaid(mermaid_syntax: str) -> str:
    """Strip verbose tool-list subtitles inside ToolNode boxes and apply color styling."""
    cleaned = re.sub(r"<hr/><small><em>__tools = .*?</em></small>", "", mermaid_syntax).strip()
    # Attach class tags directly to subgraph node definitions so Mermaid styles them without creating phantom nodes.
    cleaned = re.sub(r"(ping_agent\\3aping_responder\(.*?\))", r"\1:::pingNode", cleaned)
    cleaned = re.sub(r"(ping_agent\\3aping_tools\(.*?\))", r"\1:::pingTools", cleaned)
    cleaned = re.sub(r"(ring_agent\\3aring_responder\(.*?\))", r"\1:::ringNode", cleaned)
    cleaned = re.sub(r"(ring_agent\\3aring_tools\(.*?\))", r"\1:::ringTools", cleaned)

    color_styles = "\n\t".join(
        [
            "classDef default fill:#f8fafc,stroke:#94a3b8,color:#0f172a,line-height:1.2",
            "classDef first fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px",
            "classDef last fill:#ede9fe,stroke:#7c3aed,color:#4c1d95,stroke-width:2px",
            "classDef pingNode fill:#e0e7ff,stroke:#4f46e5,color:#1e1b4b",
            "classDef pingTools fill:#c7d2fe,stroke:#4338ca,color:#1e1b4b",
            "classDef ringNode fill:#cffafe,stroke:#0891b2,color:#083344",
            "classDef ringTools fill:#a5f3fc,stroke:#0e7490,color:#083344",
            "style intent_classification fill:#dbeafe,stroke:#2563eb,color:#1e3a8a,stroke-width:2px",
            "style human_escalation fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:2px",
            "style out_of_context fill:#ffe4e6,stroke:#e11d48,color:#881337,stroke-width:2px",
            "style ping_agent fill:#eef2ff,stroke:#4f46e5,color:#312e81,stroke-width:2px",
            "style ring_agent fill:#ecfeff,stroke:#0891b2,color:#164e63,stroke-width:2px",
        ]
    )
    cleaned = re.sub(r"\n\tclassDef .*", "", cleaned)
    return f"{cleaned}\n\t{color_styles}"


def _sync_readme_mermaid(
    readme_path: Path,
    mermaid_syntax: str,
    start_marker: str,
    end_marker: str,
) -> None:
    """Replace the Mermaid block between markers in README.md."""
    if not readme_path.exists():
        raise FileNotFoundError(f"README not found at {readme_path}")

    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(start_marker)}.*?{re.escape(end_marker)}",
        re.DOTALL,
    )
    if not pattern.search(content):
        raise ValueError(f"Missing {start_marker} ... {end_marker} markers in {readme_path}")

    replacement = f"{start_marker}\n```mermaid\n{mermaid_syntax}\n```\n{end_marker}"
    updated = pattern.sub(lambda _: replacement, content, count=1)
    readme_path.write_text(updated, encoding="utf-8")


def _export_png(graph, output_path: Path) -> None:
    """Render a LangGraph drawable graph to PNG with consistent spacing and colors."""
    png_mermaid = _clean_mermaid(
        graph.draw_mermaid(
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
    )
    draw_mermaid_png(
        mermaid_syntax=png_mermaid,
        output_file_path=str(output_path),
        background_color="white",
        padding=24,
        max_retries=3,
        retry_delay=2.0,
    )
    print(f"Saved agent graph to {output_path}")


def main() -> None:
    """Generate overview/detailed PNGs in references/ and update README.md Mermaid."""
    output_dir = PROJECT_ROOT / "references"
    output_dir.mkdir(parents=True, exist_ok=True)

    compiled_graph = PingAndRingAgentGraph().graph
    overview_graph = compiled_graph.get_graph(xray=False)
    detailed_graph = compiled_graph.get_graph(xray=True)

    overview_mermaid = _clean_mermaid(overview_graph.draw_mermaid(wrap_label_n_words=5))
    detailed_mermaid = _clean_mermaid(detailed_graph.draw_mermaid(wrap_label_n_words=5))

    readme_path = PROJECT_ROOT / "README.md"
    _sync_readme_mermaid(readme_path, overview_mermaid, README_OVERVIEW_START, README_OVERVIEW_END)
    _sync_readme_mermaid(readme_path, detailed_mermaid, README_DETAILED_START, README_DETAILED_END)
    print(f"Updated overview & detailed Mermaid diagrams in {readme_path}")

    _export_png(overview_graph, output_dir / "agent_graph.png")
    _export_png(detailed_graph, output_dir / "agent_graph_detailed.png")


if __name__ == "__main__":
    main()
