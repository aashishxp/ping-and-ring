# postgres.py

import sys

from langchain_postgres import PGEngine
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ping_and_ring.config import settings
from ping_and_ring.schema import SecretSettings
from ping_and_ring.utils.exception import AgentException
from ping_and_ring.utils.logger import get_logger


class PostgresDatabase:
    """A class to manage PostgreSQL database connections using PGEngine."""

    def __init__(self):
        # load database configuration from settings
        self.database_config = settings.database_defaults

        self.name = self.database_config.get("name")
        self.logger = get_logger(name="db.postgres")

    def _create_async_engine(self) -> AsyncEngine:
        """Creates and returns an asynchronous SQLAlchemy engine using the connection URL from SecretSettings."""
        try:
            secrets = SecretSettings()
            connection_url = secrets.connection_url
            async_engine = create_async_engine(
                connection_url,
                pool_pre_ping=True,
                pool_recycle=300,
            )
            return async_engine
        except ValueError as e:
            self.logger.error(f"AsyncEngine configuration error: {e}")
            raise AgentException(e, sys) from e

    def get_sql_engine(self) -> AsyncEngine:
        """Returns a SQLAlchemy AsyncEngine for standard SQL queries."""
        try:
            return self._create_async_engine()
        except ValueError as e:
            self.logger.error(f"SQL Engine configuration error: {e}")
            raise AgentException(e, sys) from e

    def get_vector_engine(self) -> PGEngine:
        """Returns a LangChain PGEngine for PGVectorStore operations."""
        try:
            async_engine = self._create_async_engine()
            return PGEngine.from_engine(engine=async_engine)
        except ValueError as e:
            self.logger.error(f"VectorEngine configuration error: {e}")
            raise AgentException(e, sys) from e

    def __repr__(self) -> str:
        return (
            f"<PostgresDatabase(name={self.name}, Engines=[SQL (SQLAlchemy AsyncEngine), Vector (LangChain PGEngine)])>"
        )
