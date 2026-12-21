# postgres.py

import sys

from langchain_postgres import PGEngine
from sqlalchemy.ext.asyncio import create_async_engine

from ping_and_ring.schema import SecretSettings
from ping_and_ring.utils.exception import CustomException
from ping_and_ring.utils.logger import get_logger


class PostgresDatabase:
    """A class to manage PostgreSQL database connections using PGEngine."""

    def __init__(self, name: str = "PostgresDatabase with PGVector Extension"):
        self.name = name
        self.logger = get_logger(name="db.postgres")

    def create_pg_engine(self) -> PGEngine:
        """Creates and returns a PGEngine instance using the connection URL from SecretSettings."""
        try:
            secrets = SecretSettings()
            connection_url = secrets.connection_url
            async_engine = create_async_engine(connection_url)
            return PGEngine.from_engine(engine=async_engine)
        except ValueError as e:
            self.logger.error(f"Database configuration error: {e}")
            raise CustomException(e, sys) from e

    def __repr__(self) -> str:
        return f"<PostgresDatabase(name={self.name})>"
