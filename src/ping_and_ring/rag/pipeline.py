# pipeline.py

import sys
from pathlib import Path
from typing import Any

from ping_and_ring.constants import BAREONN_DOCUMENTS_DIR
from ping_and_ring.rag.document_processor import DocumentProcessor, ProcessedFile
from ping_and_ring.rag.vector_store import VectorStore
from ping_and_ring.utils.exception import AgentException
from ping_and_ring.utils.logger import get_logger


class RAGPipeline:
    """Orchestrates document processing and vector store synchronization."""

    def __init__(
        self,
        document_processor: DocumentProcessor | None = None,
        vector_store: VectorStore | None = None,
    ) -> None:
        self.logger = get_logger(name="rag.pipeline")
        self.document_processor = document_processor or DocumentProcessor()
        self.vector_store = vector_store or VectorStore()

    async def initialize(self) -> None:
        """Initializes the underlying vector store."""
        await self.vector_store.create_vector_store()

    async def _sync_processed_file(self, processed: ProcessedFile) -> dict[str, int]:
        meta = processed.metadata
        return await self.vector_store.sync_source_documents(
            source_id=meta.source_id,
            file_name=meta.file_name,
            file_hash=meta.file_hash,
            doc_type=meta.doc_type,
            config_hash=meta.config_hash,
            documents=processed.documents,
        )

    async def ingest_file(
        self,
        file_path: str | Path,
        doc_type: str | None = None,
        source_id: str | None = None,
    ) -> dict[str, int]:
        """Processes and syncs a single source file to the vector store."""
        try:
            await self.initialize()
            processed = self.document_processor.process_file(file_path, doc_type=doc_type, source_id=source_id)
            stats = await self._sync_processed_file(processed)
            self.logger.info(f"Ingested '{processed.metadata.source_id}': {stats}")
            return stats
        except Exception as e:
            self.logger.error(f"Failed to ingest file '{file_path}': {e}")
            raise AgentException(e, sys) from e

    async def ingest_directory(
        self,
        directory: str | Path = BAREONN_DOCUMENTS_DIR,
        doc_type: str | None = None,
        recursive: bool = True,
    ) -> dict[str, Any]:
        """Processes and syncs all supported files in a directory."""
        try:
            await self.initialize()
            processed_files = self.document_processor.process_directory(
                directory=directory,
                doc_type=doc_type,
                recursive=recursive,
            )

            totals = {"added": 0, "deleted": 0, "skipped": 0}
            per_file: dict[str, dict[str, int]] = {}

            for processed in processed_files:
                stats = await self._sync_processed_file(processed)
                per_file[processed.metadata.source_id] = stats
                for key in totals:
                    totals[key] += stats[key]

            self.logger.info(f"Directory ingestion complete ({len(processed_files)} files): {totals}")
            return {"totals": totals, "files": per_file}
        except Exception as e:
            self.logger.error(f"Failed to ingest directory '{directory}': {e}")
            raise AgentException(e, sys) from e

    async def delete_source(self, source_id: str) -> list[str]:
        """Deletes a source file and all chunks it owns from the vector store."""
        try:
            await self.initialize()
            return await self.vector_store.delete_ingested_file(source_id)
        except Exception as e:
            self.logger.error(f"Failed to delete source '{source_id}': {e}")
            raise AgentException(e, sys) from e
