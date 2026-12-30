"""Generate the PingAndRingAgentGraph PNG and sync its Mermaid diagram in README.md."""

import re
from pathlib import Path

from langchain_core.runnables.graph_mermaid import draw_mermaid_png

from ping_and_ring.agent.graph import PingAndRingAgentGraph
from ping_and_ring.constants import PROJECT_ROOT

README_START_MARKER = "<!-- AGENT_GRAPH_START -->"
README_END_MARKER = "<!-- AGENT_GRAPH_END -->"


def _clean_mermaid(mermaid_syntax: str) -> str:
    """Strip verbose tool-list subtitles inside ToolNode boxes and apply color styling."""
    cleaned = re.sub(r"<hr/><small><em>__tools = .*?</em></small>", "", mermaid_syntax).strip()
    color_styles = "\n\t".join(
        [
            "classDef default fill:#f8fafc,stroke:#94a3b8,color:#0f172a,line-height:1.2",
            "classDef first fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px",
            "classDef last fill:#ede9fe,stroke:#7c3aed,color:#4c1d95,stroke-width:2px",
            "style intent_classification fill:#dbeafe,stroke:#2563eb,color:#1e3a8a,stroke-width:2px",
            "style human_escalation fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:2px",
            "style out_of_context fill:#ffe4e6,stroke:#e11d48,color:#881337,stroke-width:2px",
            "style ping_agent fill:#eef2ff,stroke:#4f46e5,color:#312e81,stroke-width:2px",
            "style ping_agent\\3aping_responder fill:#e0e7ff,stroke:#4f46e5,color:#1e1b4b",
            "style ping_agent\\3aping_tools fill:#c7d2fe,stroke:#4338ca,color:#1e1b4b",
            "style ring_agent fill:#ecfeff,stroke:#0891b2,color:#164e63,stroke-width:2px",
            "style ring_agent\\3aring_responder fill:#cffafe,stroke:#0891b2,color:#083344",
            "style ring_agent\\3aring_tools fill:#a5f3fc,stroke:#0e7490,color:#083344",
        ]
    )
    cleaned = re.sub(r"\n\tclassDef .*", "", cleaned)
    return f"{cleaned}\n\t{color_styles}"


def _sync_readme_mermaid(readme_path: Path, mermaid_syntax: str) -> None:
    """Replace the Mermaid block between markers in README.md."""
    if not readme_path.exists():
        raise FileNotFoundError(f"README not found at {readme_path}")

    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(README_START_MARKER)}.*?{re.escape(README_END_MARKER)}",
        re.DOTALL,
    )
    if not pattern.search(content):
        raise ValueError(f"Missing {README_START_MARKER} ... {README_END_MARKER} markers in {readme_path}")

    replacement = f"{README_START_MARKER}\n```mermaid\n{mermaid_syntax}\n```\n{README_END_MARKER}"
    updated = pattern.sub(lambda _: replacement, content, count=1)
    readme_path.write_text(updated, encoding="utf-8")


def main() -> None:
    """Generate references/agent_graph.{mmd,png} and update the Mermaid block in README.md."""
    output_dir = PROJECT_ROOT / "references"
    output_dir.mkdir(parents=True, exist_ok=True)
    mmd_path = output_dir / "agent_graph.mmd"
    png_path = output_dir / "agent_graph.png"

    graph = PingAndRingAgentGraph().graph.get_graph(xray=True)

    readme_mermaid = _clean_mermaid(graph.draw_mermaid(wrap_label_n_words=5))
    mmd_path.write_text(f"{readme_mermaid}\n", encoding="utf-8")
    print(f"Saved Mermaid source to {mmd_path}")

    readme_path = PROJECT_ROOT / "README.md"
    _sync_readme_mermaid(readme_path=readme_path, mermaid_syntax=readme_mermaid)
    print(f"Updated Mermaid diagram in {readme_path}")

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
        output_file_path=str(png_path),
        background_color="white",
        padding=24,
        max_retries=3,
        retry_delay=2.0,
    )
    print(f"Saved agent graph to {png_path}")


if __name__ == "__main__":
    main()
