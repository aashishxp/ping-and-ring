# vector_store.py

import sys
from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_postgres import PGVectorStore
from sqlalchemy import text

from ping_and_ring.config import settings
from ping_and_ring.db.postgres import PostgresDatabase
from ping_and_ring.utils.exception import AgentException
from ping_and_ring.utils.logger import get_logger


@dataclass(slots=True)
class IngestedFileRecord:
    """Tracks an ingested source file and the chunk IDs it owns."""

    source_id: str
    file_name: str
    file_hash: str
    doc_type: str
    config_hash: str
    chunk_ids: list[str]


def _safe_identifier(name: str) -> str:
    if not name or not name.isidentifier():
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    return name


class VectorStore:
    # ------------------------------------------------------------------
    # Initialization & store lifecycle
    # ------------------------------------------------------------------

    def __init__(self):
        """Initializes the VectorStore with configuration settings."""
        self.vector_store_config = settings.vector_store_defaults
        self.rag_config = settings.rag_defaults

        self.name = self.vector_store_config.get("name")

        self.embedding_model = settings.embedding_model

        pg_db = PostgresDatabase()
        self.sql_engine = pg_db.get_sql_engine()
        self.vector_engine = pg_db.get_vector_engine()

        self.schema_name = _safe_identifier(self.vector_store_config.get("schema_name", "vector"))

        self.tables_config = self.vector_store_config.get("table", {})
        self.documents_table_name = _safe_identifier("documents")
        self.documents_table_config = self.tables_config.get("documents", {})
        self.ingested_files_table_name = _safe_identifier("ingested_files")

        self.logger = get_logger(name="rag.vector_store")

        self.store: PGVectorStore | None = None

    async def create_vector_store(self) -> PGVectorStore:
        """Creates a vector store backed by Postgres with PGVector extension."""
        if self.store is not None:
            return self._require_store()

        try:
            store = await PGVectorStore.create(
                engine=self.vector_engine,
                schema_name=self.schema_name,
                table_name=self.documents_table_name,
                embedding_service=self.embedding_model,
                id_column=self.documents_table_config.get("id_column"),
                content_column=self.documents_table_config.get("content_column"),
                embedding_column=self.documents_table_config.get("embedding_column"),
                metadata_columns=self.documents_table_config.get("metadata_columns", []),
                metadata_json_column=self.documents_table_config.get("metadata_json_column"),
            )
            self.logger.info(f"Vector store created with following configuration: {self.vector_store_config}")
            self.store = store
            return store
        except Exception as e:
            self.logger.error(f"Failed to create vector store: {e}")
            raise AgentException(e, sys) from e

    def _require_store(self) -> PGVectorStore:
        store = self.store
        if store is None:
            raise RuntimeError("Vector store is not initialized; await create_vector_store() first.")
        return store

    # ------------------------------------------------------------------
    # Core vector store CRUD & search
    # ------------------------------------------------------------------

    async def add_documents(self, documents: list[Document]) -> list[str]:
        """Adds non-duplicate documents to the vector store and returns the added IDs."""
        try:
            unique_docs = self._deduplicate_batch(documents)
            candidate_ids = [doc.id for doc in unique_docs if doc.id is not None]
            existing_ids = await self.get_existing_document_ids(candidate_ids)

            docs_to_add = [doc for doc in unique_docs if doc.id is None or doc.id not in existing_ids]
            if not docs_to_add:
                self.logger.info("All documents already exist in the vector store; skipping add.")
                return []

            added_ids = await self._require_store().aadd_documents(docs_to_add)
            self.logger.info(
                f"Added {len(docs_to_add)} documents to the vector store "
                f"(skipped {len(documents) - len(docs_to_add)} duplicates)."
            )
            return added_ids
        except Exception as e:
            self.logger.error(f"Failed to add documents to the vector store: {e}")
            raise AgentException(e, sys) from e

    async def get_document_by_ids(self, document_ids: list[str]) -> list[Document]:
        """Retrieves documents from the vector store based on their IDs."""
        try:
            documents = await self._require_store().aget_by_ids(document_ids)
            self.logger.info(f"Retrieved {len(documents)} documents by IDs from the vector store.")
            return documents
        except Exception as e:
            self.logger.error(f"Failed to retrieve documents by IDs from the vector store: {e}")
            raise AgentException(e, sys) from e

    async def search_documents(
        self,
        query: str,
        k: int | None = None,
        doc_type: str | None = None,
    ) -> list[tuple[Document, float]]:
        """Performs a similarity search with relevance scores, optionally filtered by doc_type."""
        try:
            k = k or self.rag_config.get("k", 5)  # Default to 5 if not provided
            search_kwargs: dict[str, object] = {"k": k}
            if doc_type:
                search_kwargs["filter"] = {"doc_type": doc_type}
            results = await self._require_store().asimilarity_search_with_relevance_scores(query, **search_kwargs)
            self.logger.info(
                f"Performed similarity search for query: '{query}' with top {k} results"
                f"{f' (doc_type={doc_type})' if doc_type else ''}."
            )
            return results
        except Exception as e:
            self.logger.error(f"Failed to perform similarity search: {e}")
            raise AgentException(e, sys) from e

    async def delete_document_by_ids(self, document_ids: list[str]) -> None:
        """Deletes documents from the vector store based on their IDs."""
        try:
            await self._require_store().adelete(document_ids)
            self.logger.info(f"Deleted {len(document_ids)} documents from the vector store.")
        except Exception as e:
            self.logger.error(f"Failed to delete documents from the vector store: {e}")
            raise AgentException(e, sys) from e

    # ------------------------------------------------------------------
    # Deduplication & source tracking (ingested_files)
    # ------------------------------------------------------------------

    @staticmethod
    def _deduplicate_batch(documents: list[Document]) -> list[Document]:
        """Removes duplicate Document IDs within a single batch while preserving order."""
        seen_ids: set[str] = set()
        unique_docs: list[Document] = []
        for doc in documents:
            if doc.id is not None:
                if doc.id in seen_ids:
                    continue
                seen_ids.add(doc.id)
            unique_docs.append(doc)
        return unique_docs

    async def get_existing_document_ids(self, document_ids: list[str]) -> set[str]:
        """Returns the subset of document_ids that already exist in the documents table."""
        if not document_ids:
            return set()
        id_column = _safe_identifier(self.documents_table_config.get("id_column", "id"))
        query = text(
            f"SELECT {id_column} FROM {self.schema_name}.{self.documents_table_name} WHERE {id_column} = ANY(:ids)"
        )
        async with self.sql_engine.connect() as conn:
            result = await conn.execute(query, {"ids": document_ids})
            return {row[0] for row in result.fetchall()}

    async def get_ingested_file(self, source_id: str) -> IngestedFileRecord | None:
        """Fetches an ingested file record by its source_id."""
        try:
            query = text(
                f"""
                SELECT source_id, file_name, file_hash, doc_type, config_hash, chunk_ids
                FROM {self.schema_name}.{self.ingested_files_table_name}
                WHERE source_id = :source_id
                """
            )
            async with self.sql_engine.connect() as conn:
                row = (await conn.execute(query, {"source_id": source_id})).mappings().first()
            return IngestedFileRecord(**row) if row else None
        except Exception as e:
            self.logger.error(f"Failed to get ingested file '{source_id}': {e}")
            raise AgentException(e, sys) from e

    async def find_ingested_file_by_hash(self, file_hash: str, config_hash: str) -> IngestedFileRecord | None:
        """Finds an ingested file record matching file_hash and config_hash (e.g. renamed/moved copies)."""
        try:
            query = text(
                f"""
                SELECT source_id, file_name, file_hash, doc_type, config_hash, chunk_ids
                FROM {self.schema_name}.{self.ingested_files_table_name}
                WHERE file_hash = :file_hash AND config_hash = :config_hash
                LIMIT 1
                """
            )
            async with self.sql_engine.connect() as conn:
                row = (
                    (await conn.execute(query, {"file_hash": file_hash, "config_hash": config_hash})).mappings().first()
                )
            return IngestedFileRecord(**row) if row else None
        except Exception as e:
            self.logger.error(f"Failed to look up ingested file by hash: {e}")
            raise AgentException(e, sys) from e

    async def upsert_ingested_file(self, record: IngestedFileRecord) -> None:
        """Inserts or updates an ingested file record."""
        try:
            query = text(
                f"""
                INSERT INTO {self.schema_name}.{self.ingested_files_table_name}
                    (source_id, file_name, file_hash, doc_type, config_hash, chunk_ids)
                VALUES
                    (:source_id, :file_name, :file_hash, :doc_type, :config_hash, :chunk_ids)
                ON CONFLICT (source_id) DO UPDATE SET
                    file_name = EXCLUDED.file_name,
                    file_hash = EXCLUDED.file_hash,
                    doc_type = EXCLUDED.doc_type,
                    config_hash = EXCLUDED.config_hash,
                    chunk_ids = EXCLUDED.chunk_ids,
                    updated_at = now()
                """
            )
            async with self.sql_engine.begin() as conn:
                await conn.execute(
                    query,
                    {
                        "source_id": record.source_id,
                        "file_name": record.file_name,
                        "file_hash": record.file_hash,
                        "doc_type": record.doc_type,
                        "config_hash": record.config_hash,
                        "chunk_ids": record.chunk_ids,
                    },
                )
        except Exception as e:
            self.logger.error(f"Failed to upsert ingested file '{record.source_id}': {e}")
            raise AgentException(e, sys) from e

    async def sync_source_documents(
        self,
        source_id: str,
        file_name: str,
        file_hash: str,
        doc_type: str,
        config_hash: str,
        documents: list[Document],
    ) -> dict[str, int]:
        """Synchronizes chunks for a source file using per-file isolation (adds new, removes stale)."""
        try:
            unique_docs = self._deduplicate_batch(documents)
            existing_by_source = await self.get_ingested_file(source_id)

            if (
                existing_by_source is not None
                and existing_by_source.file_hash == file_hash
                and existing_by_source.config_hash == config_hash
            ):
                self.logger.info(f"Source '{source_id}' unchanged; skipping ingestion.")
                return {"added": 0, "deleted": 0, "skipped": len(unique_docs)}

            if existing_by_source is None:
                existing_by_hash = await self.find_ingested_file_by_hash(file_hash, config_hash)
                if existing_by_hash is not None:
                    self.logger.info(
                        f"Source '{source_id}' matches already-ingested '{existing_by_hash.source_id}'; skipping."
                    )
                    return {"added": 0, "deleted": 0, "skipped": len(unique_docs)}

            new_ids = [doc.id for doc in unique_docs if doc.id is not None]
            new_id_set = set(new_ids)
            stale_ids = (
                [cid for cid in existing_by_source.chunk_ids if cid not in new_id_set]
                if existing_by_source is not None
                else []
            )

            added_ids = await self.add_documents(unique_docs)
            if stale_ids:
                await self.delete_document_by_ids(stale_ids)

            await self.upsert_ingested_file(
                IngestedFileRecord(
                    source_id=source_id,
                    file_name=file_name,
                    file_hash=file_hash,
                    doc_type=doc_type,
                    config_hash=config_hash,
                    chunk_ids=new_ids,
                )
            )
            return {
                "added": len(added_ids),
                "deleted": len(stale_ids),
                "skipped": len(unique_docs) - len(added_ids),
            }
        except Exception as e:
            self.logger.error(f"Failed to sync source documents for '{source_id}': {e}")
            raise AgentException(e, sys) from e

    async def delete_ingested_file(self, source_id: str) -> list[str]:
        """Deletes an ingested file record and all chunks it owns from the vector store."""
        try:
            record = await self.get_ingested_file(source_id)
            if record is None:
                return []
            if record.chunk_ids:
                await self.delete_document_by_ids(record.chunk_ids)
            query = text(
                f"DELETE FROM {self.schema_name}.{self.ingested_files_table_name} WHERE source_id = :source_id"
            )
            async with self.sql_engine.begin() as conn:
                await conn.execute(query, {"source_id": source_id})
            self.logger.info(f"Deleted ingested file '{source_id}' and {len(record.chunk_ids)} owned chunks.")
            return record.chunk_ids
        except Exception as e:
            self.logger.error(f"Failed to delete ingested file '{source_id}': {e}")
            raise AgentException(e, sys) from e
