"""LLM provider descriptions and Goose configuration import.

Goose custom providers (``~/.config/goose/custom_providers/*.json``) are imported so
the same catalog works both through ``goose run`` and by calling their
OpenAI-compatible API directly.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

GOOSE_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "goose"

# Goose built-in providers (models are typed by hand when they cannot be listed).
GOOSE_BUILTIN = ["openai", "anthropic", "google", "ollama", "openrouter", "groq", "azure_openai", "databricks"]


@dataclass
class Provider:
    name: str
    display_name: str
    base_url: str = ""  # OpenAI-compatible base URL (".../v1"); "" = only usable through its backend
    models: list[str] = field(default_factory=list)
    api_key_env: str = ""
    api_key: str = ""
    source: str = ""  # goose | config | local | env | builtin | preset
    default_model: str = ""
    command: list[str] = field(default_factory=list)  # command backend: argv template
    # Extra request fields per model, e.g. {"zai-org/GLM-5.3-Flash": {"reasoning_effort": "low"}};
    # "*" applies to every model. Read from Goose custom providers or llm.extra_providers.
    request_params: dict[str, dict] = field(default_factory=dict)

    def params_for(self, model: str) -> dict:
        return {**self.request_params.get("*", {}), **self.request_params.get(model, {})}

    @property
    def openai_compatible(self) -> bool:
        return bool(self.base_url)


def _yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        import yaml

        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def goose_config() -> dict:
    return _yaml(GOOSE_DIR / "config.yaml")


def goose_defaults() -> tuple[str, str]:
    """(provider, model) Goose uses when none is given (new and legacy config keys)."""
    cfg = goose_config()
    provider = cfg.get("active_provider") or cfg.get("GOOSE_PROVIDER") or ""
    model = cfg.get("GOOSE_MODEL") or ""
    entry = (cfg.get("providers") or {}).get(provider)
    if isinstance(entry, dict) and entry.get("model"):
        model = entry["model"]
    return str(provider), str(model)


def goose_configured_providers() -> dict[str, str]:
    """{provider: model} for providers enabled in Goose's config.yaml."""
    out: dict[str, str] = {}
    for name, entry in (goose_config().get("providers") or {}).items():
        if isinstance(entry, dict) and entry.get("enabled", True):
            out[str(name)] = str(entry.get("model") or "")
    return out


def goose_custom_providers() -> list[Provider]:
    providers = []
    cp = GOOSE_DIR / "custom_providers"
    if cp.is_dir():
        for f in sorted(cp.glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            name = d.get("name") or f.stem
            params = {m["name"]: dict(m["request_params"]) for m in d.get("models", [])
                      if isinstance(m, dict) and m.get("name") and isinstance(m.get("request_params"), dict)}
            providers.append(Provider(
                name=name,
                display_name=d.get("display_name", name),
                base_url=d.get("base_url", "").rstrip("/"),
                models=[m["name"] if isinstance(m, dict) else str(m) for m in d.get("models", [])],
                api_key_env=d.get("api_key_env") or f"{name.upper().replace('-', '_')}_API_KEY",
                source="goose",
                request_params=params,
            ))
    return providers


def config_providers(extra: list | None) -> list[Provider]:
    return [Provider(
        name=e["name"],
        display_name=e.get("display_name", e["name"]),
        base_url=e.get("base_url", "").rstrip("/"),
        models=list(e.get("models", [])),
        api_key_env=e.get("api_key_env", ""),
        api_key=e.get("api_key", ""),
        source="config",
        request_params=dict(e.get("request_params") or {}),
    ) for e in (extra or []) if e.get("name")]


def resolve_api_key(p: Provider, use_goose_secrets: bool = True) -> str:
    if p.api_key:
        return p.api_key
    if p.api_key_env and os.environ.get(p.api_key_env):
        return os.environ[p.api_key_env]
    if use_goose_secrets and p.api_key_env:
        val = _yaml(GOOSE_DIR / "secrets.yaml").get(p.api_key_env)
        if val:
            return str(val)
    return ""
