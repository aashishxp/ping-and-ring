# vector_store.py

import asyncio
import selectors
import sys
import uuid

from langchain_core.documents import Document
from langchain_postgres import PGVectorStore

from ping_and_ring.config import settings
from ping_and_ring.db.postgres import PostgresDatabase
from ping_and_ring.utils.exception import CustomException
from ping_and_ring.utils.logger import get_logger


class VectorStore:
    def __init__(self, name: str = "VectorStore on top of PostgresDatabase with PGVector Extension"):
        self.name = name
        self.embedding_model = settings.embedding_model
        self.pg_engine = PostgresDatabase().create_pg_engine()
        self.vector_store_config = settings.vector_store_defaults
        self.logger = get_logger(name="rag.vector_store")

    async def create_vector_store(self) -> PGVectorStore:
        """Creates a vector store backed by Postgres with PGVector extension."""
        try:
            vector_store = await PGVectorStore.create(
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
            self.logger.info(f"Vector store created with  following configuration: {self.vector_store_config}")
            return vector_store
        except Exception as e:
            self.logger.error(f"Failed to create vector store: {e}")
            raise CustomException(e, sys) from e
