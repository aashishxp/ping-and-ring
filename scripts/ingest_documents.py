"""On-demand RAG document ingestion script."""

import argparse
import asyncio
import sys
from pathlib import Path

from ping_and_ring.constants import BAREONN_DOCUMENTS_DIR
from ping_and_ring.rag.pipeline import RAGPipeline


async def _run(args: argparse.Namespace) -> None:
    pipeline = RAGPipeline()
    if args.file:
        stats = await pipeline.ingest_file(args.file, doc_type=args.doc_type)
        print(f"File sync result: {stats}")
        return

    summary = await pipeline.ingest_directory(directory=args.dir, doc_type=args.doc_type)
    print(f"Totals: {summary['totals']}")
    for source_id, stats in summary["files"].items():
        print(f"  {source_id}: {stats}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest documents into the RAG vector store.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=BAREONN_DOCUMENTS_DIR,
        help="Directory to ingest (defaults to BAREONN_DOCUMENTS_DIR).",
    )
    parser.add_argument("--file", type=Path, default=None, help="Optional single file to ingest instead of --dir.")
    parser.add_argument("--doc-type", type=str, default=None, help="Optional explicit doc_type override.")
    args = parser.parse_args()
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(_run(args), loop_factory=loop_factory)


if __name__ == "__main__":
    main()
