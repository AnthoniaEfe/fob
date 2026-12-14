"""Pydantic models for experiment identity and local runtime settings."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["openai", "gemini", "anthropic"]
DatasetName = Literal["swebench_lite", "swebench_verified"]


class ModelConfig(BaseModel):
    """LLM identity recorded in the experiment hash."""

    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())

    provider: ProviderName
    model_id: str
    temperature: float
    max_output_tokens: int
    input_usd_per_1m_tokens: float
    output_usd_per_1m_tokens: float


class DatasetConfig(BaseModel):
    """Dataset name and the frozen instance-id list.

    ``instance_ids`` may be empty at the schema level so incomplete drafts can
    still be hashed. Order is significant and is not sorted before hashing.
    ``require_frozen_subset`` rejects empty or duplicate lists before resolve.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: DatasetName
    subset_seed: int
    instance_ids: list[str]


class BudgetConfig(BaseModel):
    """Per-instance budgets that define the experiment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_steps: int
    max_usd: float
    max_wall_seconds: int


class ExperimentConfig(BaseModel):
    """Everything that identifies an experiment.

    There are no defaults. Omitting a key is a validation error, so a later
    change to a code default cannot silently change the hash.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    name: str
    seed: int
    model: ModelConfig
    prompt_version: str
    dataset: DatasetConfig
    budget: BudgetConfig


class RuntimeConfig(BaseSettings):
    """Machine-local settings. These are never part of the config hash."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    database_url: str = "postgresql+psycopg://sweagent:sweagent@localhost:5432/sweagent_lab"
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    cache_dir: Path = Path(".cache")
    output_dir: Path = Path("outputs")
    parallelism: int = 1
