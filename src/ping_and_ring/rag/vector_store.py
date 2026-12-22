# vector_store.py

import sys

from langchain_core.documents import Document
from langchain_postgres import PGVectorStore

from ping_and_ring.config import settings
from ping_and_ring.db.postgres import PostgresDatabase
from ping_and_ring.utils.exception import CustomException
from ping_and_ring.utils.logger import get_logger


class VectorStore:
    def __init__(self):
        """Initializes the VectorStore with configuration settings."""
        self.vector_store_config = settings.vector_store_defaults

        self.name = self.vector_store_config.get("name")

        self.embedding_model = settings.embedding_model
        self.pg_engine = PostgresDatabase().create_pg_engine()

        self.logger = get_logger(name="rag.vector_store")

        self.store: PGVectorStore | None = None

    async def create_vector_store(self) -> PGVectorStore:
        """Creates a vector store backed by Postgres with PGVector extension."""
        if self.store is not None:
            return self.store

        try:
            self.store = await PGVectorStore.create(
                engine=self.pg_engine,
                schema_name=self.vector_store_config.get("schema_name"),
                table_name=self.vector_store_config.get("table_name"),
                embedding_service=self.embedding_model,
                id_column=self.vector_store_config.get("id_column"),
                content_column=self.vector_store_config.get("content_column"),
                embedding_column=self.vector_store_config.get("embedding_column"),
                metadata_columns=self.vector_store_config.get("metadata_columns", []),
                metadata_json_column=self.vector_store_config.get("metadata_json_column"),
            )
            self.logger.info(f"Vector store created with following configuration: {self.vector_store_config}")
            return self.store
        except Exception as e:
            self.logger.error(f"Failed to create vector store: {e}")
            raise CustomException(e, sys) from e

    def _require_store(self) -> PGVectorStore:
        if self.store is None:
            raise RuntimeError("Vector store is not initialized; await create_vector_store() first.")
        return self.store

    async def add_documents(self, documents: list[Document]) -> None:
        """Adds documents to the vector store."""
        try:
            await self._require_store().aadd_documents(documents)
            self.logger.info(f"Added {len(documents)} documents to the vector store.")
        except Exception as e:
            self.logger.error(f"Failed to add documents to the vector store: {e}")
            raise CustomException(e, sys) from e

    async def search_documents(self, query: str, k: int) -> list[tuple[Document, float]]:
        """Performs a similarity search with relevance scores."""
        try:
            k = k or self.vector_store_config.get("k", 5)  # Default to 5 if not provided
            results = await self._require_store().asimilarity_search_with_relevance_scores(query, k=k)
            self.logger.info(f"Performed similarity search for query: '{query}' with top {k} results.")
            return results
        except Exception as e:
            self.logger.error(f"Failed to perform similarity search: {e}")
            raise CustomException(e, sys) from e

    async def get_document_by_ids(self, document_ids: list[str]) -> list[Document]:
        """Retrieves documents from the vector store based on their IDs."""
        try:
            documents = await self._require_store().aget_by_ids(document_ids)
            self.logger.info(f"Retrieved {len(documents)} documents by IDs from the vector store.")
            return documents
        except Exception as e:
            self.logger.error(f"Failed to retrieve documents by IDs from the vector store: {e}")
            raise CustomException(e, sys) from e

    async def delete_document_by_ids(self, document_ids: list[str]) -> None:
        """Deletes documents from the vector store based on their IDs."""
        try:
            await self._require_store().adelete(document_ids)
            self.logger.info(f"Deleted {len(document_ids)} documents from the vector store.")
        except Exception as e:
            self.logger.error(f"Failed to delete documents from the vector store: {e}")
            raise CustomException(e, sys) from e
