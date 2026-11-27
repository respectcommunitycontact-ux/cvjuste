"""Réglages de l'application et stockage de la clé API."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "CV Juste"
KEYRING_SERVICE = "cvjuste-anthropic"


def app_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    d = base / "CVJuste"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    provider: str = "claude"  # claude | ollama
    claude_model: str = "claude-sonnet-5-5"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:14b"
    rewrite_strength: str = "moderee"  # legere | moderee | forte
    writing_sample: str = ""  # un texte écrit par l'utilisateur, pour caler la voix
    candidate_notes: str = ""  # faits vrais à pouvoir utiliser (chiffres, projets oubliés…)
    use_ai_for_offer: bool = True
    last_cv_path: str = ""
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Settings":
        p = app_dir() / "settings.json"
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                return cls(**known)
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        (app_dir() / "settings.json").write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ clé API

def get_api_key() -> str:
    env = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if env:
        return env
    try:
        import keyring

        k = keyring.get_password(KEYRING_SERVICE, "api_key")
        if k:
            return k
    except Exception:
        pass
    p = app_dir() / ".api_key"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def set_api_key(key: str) -> str:
    """Enregistre la clé dans le trousseau du système si possible. Retourne l'endroit utilisé."""
    key = key.strip()
    try:
        import keyring

        if key:
            keyring.set_password(KEYRING_SERVICE, "api_key", key)
        else:
            try:
                keyring.delete_password(KEYRING_SERVICE, "api_key")
            except Exception:
                pass
        return "trousseau du système"
    except Exception:
        p = app_dir() / ".api_key"
        if key:
            p.write_text(key, encoding="utf-8")
            try:
                os.chmod(p, 0o600)
            except Exception:
                pass
        elif p.exists():
            p.unlink()
        return str(p)
