# config.py
from ping_and_ring.agent.model_garden.embedding_factory import GoogleEmbeddingProvider
from ping_and_ring.agent.model_garden.llm_factory import GoogleLLMProvider, GroqLLMProvider, OpenAILLMProvider
from ping_and_ring.constants import APP_CONFIG_FILE_PATH
from ping_and_ring.schema import AppDetails
from ping_and_ring.utils.common import CommonUtils

# Registry for LLM & Embedding providers
_LLM_PROVIDER_REGISTRY = {
    "google": GoogleLLMProvider,
    "openai": OpenAILLMProvider,
    "groq": GroqLLMProvider,
}

_EMBEDDING_PROVIDER_REGISTRY = {
    "google": GoogleEmbeddingProvider,
}


class AppSettings:
    def __init__(self):
        # 1. Load data into stateful instance variables so other methods can access them
        self._raw_config = CommonUtils().read_file(APP_CONFIG_FILE_PATH)

        # 2. Extract base components
        self.app_details = AppDetails(**self._raw_config["app"])
        self.llm_defaults = self._raw_config["llm"]["defaults"]
        self.llm_performance_tiers = self._raw_config["llm"]["performance_tiers"]
        self.embedding_defaults = self._raw_config["embedding"]["defaults"]
        self.database_defaults = self._raw_config["sql_database"]["defaults"]
        self.memory_defaults = self._raw_config["memory"]["defaults"]
        self.checkpointer_defaults = self._raw_config["memory"]["checkpointer"]["defaults"]
        self.store_defaults = self._raw_config["memory"].get("store", {}).get("defaults", {})
        self.vector_store_defaults = self._raw_config["vector_store"]["defaults"]
        self.object_storage_defaults = self._raw_config["object_storage"]["defaults"]
        self.rag_defaults = self._raw_config["rag"]["defaults"]

        # 3. Instantiate the configured LLMs
        self.fast_llm = self._init_llm_by_tier(performance_tier="fast")
        self.balanced_llm = self._init_llm_by_tier(performance_tier="balanced")
        self.expert_llm = self._init_llm_by_tier(performance_tier="expert")

        # 4. Instantiate the configured embedding model
        self.embedding_model = self._init_embedding_model()

        # 5. Map tasks to LLMs and expose task-specific configs
        self.task_configs = self._raw_config.get("task_llm_mapping", {})
        self.task_llm_mapping = {}
        for task, config in self.task_configs.items():
            tier = config.get("tier")
            if tier not in self.llm_performance_tiers:
                raise ValueError(f"Unknown performance tier '{tier}' for task '{task}'")
            self.task_llm_mapping[task] = getattr(self, f"{tier}_llm")

    def _init_llm_by_tier(self, performance_tier: str):
        """Initializes the provider configured for a performance tier."""
        if performance_tier not in self.llm_performance_tiers:
            raise ValueError(f"Unknown performance tier: {performance_tier}")

        tier_data = self.llm_performance_tiers[performance_tier]

        # 1. Extract provider and model info
        provider_name, model_id = tier_data["model"].split(":")

        # 2. Look up the provider class dynamically from the registry
        provider_class = _LLM_PROVIDER_REGISTRY.get(provider_name)
        if not provider_class:
            supported = ", ".join(_LLM_PROVIDER_REGISTRY.keys())
            raise ValueError(f"Unsupported provider: {provider_name}. Supported are: {supported}")

        # 3. Let the provider resolve and pass its own authentication credentials.
        return provider_class(model_id=model_id).get_chat_model()

    def _init_embedding_model(self):
        """Initializes the embedding model configured in the app settings."""
        provider_name, model_id = self.embedding_defaults["model"].split(":")
        provider_class = _EMBEDDING_PROVIDER_REGISTRY.get(provider_name)
        if not provider_class:
            supported = ", ".join(_EMBEDDING_PROVIDER_REGISTRY.keys())
            raise ValueError(f"Unsupported embedding provider: {provider_name}. Supported are: {supported}")

        return provider_class(model_id=model_id).get_embedding_model(
            output_dimensionality=self.embedding_defaults.get("model_kwargs", {}).get("dimension", 768)
        )

    def __repr__(self) -> str:
        dimension = self.embedding_defaults.get("model_kwargs", {}).get("dimension", 768)
        return (
            "AppSettings("
            f"app_name={self.app_details.name}, "
            f"version={self.app_details.version}, "
            f"llm_performance_tiers={self.llm_performance_tiers}, "
            f"embedding_model={self.embedding_defaults.get('model')} "
            f"with {dimension} dimensions."
            ")"
        )


# Single instantiation to prevent multi-read disk overhead
settings = AppSettings()
