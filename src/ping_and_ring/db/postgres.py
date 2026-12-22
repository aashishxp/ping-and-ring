# postgres.py

import sys

from langchain_postgres import PGEngine
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ping_and_ring.config import settings
from ping_and_ring.schema import SecretSettings
from ping_and_ring.utils.exception import CustomException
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
            async_engine = create_async_engine(connection_url)
            return async_engine
        except ValueError as e:
            self.logger.error(f"Database configuration error: {e}")
            raise CustomException(e, sys) from e

    def create_pg_engine(self) -> PGEngine:
        """Creates and returns a PGEngine instance using the connection URL from SecretSettings."""
        try:
            async_engine = self._create_async_engine()
            return PGEngine.from_engine(engine=async_engine)
        except ValueError as e:
            self.logger.error(f"Database configuration error: {e}")
            raise CustomException(e, sys) from e

    def __repr__(self) -> str:
        return f"<PostgresDatabase(name={self.name})>"
