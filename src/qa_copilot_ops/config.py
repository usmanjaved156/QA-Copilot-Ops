"""Centralized runtime configuration for QA-Copilot Ops."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings resolved from environment variables."""

    llm_provider: str = "rule_grounded"
    model_name: str = "grounded-qa-v1"
    temperature: float = 0.0
    max_input_chars: int = 12000
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:latest"
    openai_api_base: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    db_path: Path = PROJECT_ROOT / "data" / "runtime" / "qa_copilot_hitl.sqlite3"
    knowledge_base_dir: Path = PROJECT_ROOT / "data" / "knowledge_base"
    api_host: str = "127.0.0.1"
    api_port: int = 8090
    streamlit_port: int = 8502
    simulate_guardrail_bypass: bool = False

    @classmethod
    def from_env(cls) -> Settings:
        db_raw = os.getenv("QA_COPILOT_DB_PATH")
        db_path = Path(db_raw) if db_raw else PROJECT_ROOT / "data" / "runtime" / "qa_copilot_hitl.sqlite3"
        if not db_path.is_absolute():
            db_path = PROJECT_ROOT / db_path

        kb_raw = os.getenv("QA_COPILOT_KB_DIR")
        kb_path = Path(kb_raw) if kb_raw else PROJECT_ROOT / "data" / "knowledge_base"
        if not kb_path.is_absolute():
            kb_path = PROJECT_ROOT / kb_path

        return cls(
            llm_provider=os.getenv("QA_COPILOT_LLM_PROVIDER", "rule_grounded").strip().lower(),
            model_name=os.getenv("QA_COPILOT_MODEL_NAME", "grounded-qa-v1").strip(),
            temperature=float(os.getenv("QA_COPILOT_TEMPERATURE", "0.0")),
            max_input_chars=int(os.getenv("QA_COPILOT_MAX_INPUT_CHARS", "12000")),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"),
            ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2:latest").strip(),
            openai_api_base=os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1").rstrip("/"),
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            db_path=db_path,
            knowledge_base_dir=kb_path,
            api_host=os.getenv("QA_COPILOT_API_HOST", "127.0.0.1").strip(),
            api_port=int(os.getenv("QA_COPILOT_API_PORT", "8090")),
            streamlit_port=int(os.getenv("QA_COPILOT_STREAMLIT_PORT", "8502")),
            simulate_guardrail_bypass=_env_bool("SIMULATE_GUARDRAIL_BYPASS", False),
        )
