# embedding_factory.py

import sys
from abc import ABC, abstractmethod

from langchain_core.embeddings import Embeddings
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from ping_and_ring.schema import SecretSettings
from ping_and_ring.utils.exception import CustomException
from ping_and_ring.utils.logger import get_logger


class EmbeddingProvider(ABC):
    """Factory class for creating embedding models."""

    def __init__(self, provider_name: str, model_id: str):
        self.provider_name: str = provider_name
        self.model_id: str = model_id
        self.auth_params: dict[str, str] = self._resolve_auth()

    def _resolve_auth(self) -> dict[str, str]:
        """Resolve provider credentials, preferring a cloud project over an API key."""
        # All Secrets
        secrets = SecretSettings()

        # Resolve project ID or API key based on provider
        project_secret = getattr(secrets, f"{self.provider_name}_cloud_project", None)
        project_id = project_secret.get_secret_value() if project_secret else None
        if project_id:
            return {"project": project_id}

        api_key_secret = getattr(secrets, f"{self.provider_name}_api_key", None)
        api_key = api_key_secret.get_secret_value() if api_key_secret else None
        if api_key:
            return {"api_key": api_key}

        raise ValueError(
            f"No authentication configured for provider '{self.provider_name}'; "
            f"set {self.provider_name.upper()}_API_KEY"
            + (f" or {self.provider_name.upper()}_CLOUD_PROJECT" if self.provider_name == "google" else "")
        )

    @abstractmethod
    def get_embedding_model(self, **kwargs) -> Embeddings:
        """Instantiates and returns the configured embedding model."""
        raise NotImplementedError("Subclasses must implement this method.")

    def __repr__(self) -> str:
        return f"<EmbeddingProvider(provider_name={self.provider_name}, model_id={self.model_id})>"


class GoogleEmbeddingProvider(EmbeddingProvider):
    """Concrete implementation for Google embedding provider."""

    def __init__(self, model_id: str):
        super().__init__(provider_name="google", model_id=model_id)
        self.logger = get_logger(name="model_garden/embedding_factory: GoogleEmbeddingProvider")

    def get_embedding_model(self, **kwargs) -> GoogleGenerativeAIEmbeddings:
        """Instantiate and return the Google Generative AI embedding model."""
        try:
            embedding_model = GoogleGenerativeAIEmbeddings(model=self.model_id, **self.auth_params, **kwargs)
            return embedding_model
        except Exception as e:
            self.logger.error("Failed to instantiate an embedding model from Google!")
            raise CustomException(e, sys) from e
