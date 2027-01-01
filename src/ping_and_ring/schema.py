# schema.py
from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

from ping_and_ring.constants import ENV_FILE_PATH


# ::::::: App ::::::::
class AppDetails(BaseModel):
    """Represents the details of the application."""

    name: str
    version: str
    tags: list[str]
    description: str
    defaults: dict[str, str | bool]


# ::::: Secrets ::::::::
class SecretSettings(BaseSettings):
    """Loads and validates keys strictly from the local environment or .env file."""

    # LLM & Embedding Providers (set only the provider(s) configured in config.yaml)
    google_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None

    # PostgreSQL Database (Required)
    db_host: SecretStr | None = None
    db_name: SecretStr | None = None
    db_user: SecretStr | None = None
    db_password: SecretStr | None = None

    # Optional: GCP Project Auth (alternative to google_api_key for Vertex AI / GCP)
    google_cloud_project: SecretStr | None = None

    # Optional: S3-Compatible Object Storage (media artifacts & KB downloads)
    aws_endpoint_url_s3: str | None = None
    aws_access_key_id: SecretStr | None = None
    aws_secret_access_key: SecretStr | None = None
    aws_region: str | None = None

    # Optional: LangSmith Tracing & Observability
    langsmith_tracing: bool = False
    langsmith_endpoint: str | None = None
    langsmith_api_key: SecretStr | None = None
    langsmith_agent_id: str | None = None
    langsmith_agent_environment: str | None = None

    @property
    def connection_url(self) -> URL:
        if not all([self.db_host, self.db_name, self.db_user, self.db_password]):
            raise ValueError("Database configuration is incomplete; set DB_HOST, DB_NAME, DB_USER, and DB_PASSWORD.")

        return URL.create(
            drivername="postgresql",
            username=self.db_user.get_secret_value(),
            password=self.db_password.get_secret_value(),
            host=self.db_host.get_secret_value(),
            database=self.db_name.get_secret_value(),
            query={"sslmode": "require", "channel_binding": "require"},
        )

    @property
    def psycopg_connection_uri(self) -> str:
        """Return a libpq/psycopg-compatible connection URI string with credentials."""
        return self.connection_url.render_as_string(hide_password=False)

    # Instructs Pydantic to look for the file path provided by constants.py
    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH,
        env_file_encoding="utf-8",
        extra="ignore",  # Keeps system environment noise isolated
    )
