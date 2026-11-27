"""Réglages de l'application, fournisseurs d'IA et stockage des clés API."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "CV Juste"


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


# ------------------------------------------------------------------ fournisseurs
# kind : anthropic | openai (API compatible OpenAI) | gemini | ollama
# Les modèles par défaut ne sont que des suggestions : « Lister les modèles » montre
# ceux réellement disponibles sur ton compte.

PROVIDERS: dict[str, dict] = {
    "claude": {"label": "Claude (Anthropic)", "kind": "anthropic", "url": "https://api.anthropic.com/v1",
               "model": "claude-sonnet-5-5", "env": "ANTHROPIC_API_KEY", "key_site": "console.anthropic.com",
               "hint": "La meilleure qualité d'écriture pour ce type de tâche. Payant à l'usage."},
    "openai": {"label": "OpenAI (ChatGPT)", "kind": "openai", "url": "https://api.openai.com/v1",
               "model": "gpt-5-mini", "env": "OPENAI_API_KEY", "key_site": "platform.openai.com/api-keys",
               "hint": "La clé API est différente de l'abonnement ChatGPT Plus : elle se paie à part, à l'usage."},
    "gemini": {"label": "Google Gemini", "kind": "gemini", "url": "https://generativelanguage.googleapis.com/v1beta",
               "model": "gemini-2.5-flash", "env": "GEMINI_API_KEY", "key_site": "aistudio.google.com/apikey",
               "hint": "Offre gratuite avec limites quotidiennes. Pratique pour commencer."},
    "mistral": {"label": "Mistral AI", "kind": "openai", "url": "https://api.mistral.ai/v1",
                "model": "mistral-large-latest", "env": "MISTRAL_API_KEY", "key_site": "console.mistral.ai",
                "hint": "Entreprise française, très bon en français. Offre gratuite limitée."},
    "deepseek": {"label": "DeepSeek", "kind": "openai", "url": "https://api.deepseek.com/v1",
                 "model": "deepseek-chat", "env": "DEEPSEEK_API_KEY", "key_site": "platform.deepseek.com",
                 "hint": "Très bon marché. Les données sont traitées en Chine."},
    "openrouter": {"label": "OpenRouter (tous les modèles)", "kind": "openai", "url": "https://openrouter.ai/api/v1",
                   "model": "openrouter/auto", "env": "OPENROUTER_API_KEY", "key_site": "openrouter.ai/keys",
                   "hint": "Une seule clé pour des centaines de modèles (Claude, GPT, Gemini, Llama…), dont certains gratuits."},
    "groq": {"label": "Groq", "kind": "openai", "url": "https://api.groq.com/openai/v1",
             "model": "llama-3.3-70b-versatile", "env": "GROQ_API_KEY", "key_site": "console.groq.com/keys",
             "hint": "Très rapide, offre gratuite. Modèles open source."},
    "ollama": {"label": "Ollama (local, gratuit)", "kind": "ollama", "url": "http://localhost:11434",
               "model": "qwen3:14b", "env": "", "key_site": "ollama.com",
               "hint": "Tout reste sur ton ordinateur. Il faut au moins 16 Go de mémoire vive et un modèle de 12 à 14 milliards de paramètres."},
    "custom": {"label": "Autre serveur compatible OpenAI", "kind": "openai", "url": "http://localhost:1234/v1",
               "model": "", "env": "", "key_site": "",
               "hint": "LM Studio, vLLM, Jan, Together, Fireworks… Indique l'adresse se terminant par /v1. Clé facultative."},
}


@dataclass
class Settings:
    provider: str = "claude"
    models: dict = field(default_factory=dict)  # fournisseur -> modèle choisi
    urls: dict = field(default_factory=dict)  # fournisseur -> adresse personnalisée (ollama, custom)
    # anciens champs, gardés pour lire les réglages de la version 1.0
    claude_model: str = "claude-sonnet-5-5"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:14b"
    rewrite_strength: str = "moderee"  # legere | moderee | forte
    writing_sample: str = ""
    candidate_notes: str = ""
    use_ai_for_offer: bool = True
    last_cv_path: str = ""
    extra: dict = field(default_factory=dict)

    def model_for(self, provider: str | None = None) -> str:
        p = provider or self.provider
        return self.models.get(p) or PROVIDERS.get(p, {}).get("model", "")

    def url_for(self, provider: str | None = None) -> str:
        p = provider or self.provider
        return (self.urls.get(p) or PROVIDERS.get(p, {}).get("url", "")).rstrip("/")

    @property
    def kind(self) -> str:
        return PROVIDERS.get(self.provider, PROVIDERS["claude"])["kind"]

    @property
    def label(self) -> str:
        return f"{PROVIDERS.get(self.provider, {}).get('label', self.provider)} · {self.model_for()}"

    @classmethod
    def load(cls) -> "Settings":
        p = app_dir() / "settings.json"
        s = cls()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                s = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            except Exception:
                pass
        # migration depuis la version 1.0
        s.models.setdefault("claude", s.claude_model)
        s.models.setdefault("ollama", s.ollama_model)
        s.urls.setdefault("ollama", s.ollama_url)
        if s.provider not in PROVIDERS:
            s.provider = "claude"
        return s

    def save(self) -> None:
        (app_dir() / "settings.json").write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ clés API

def _service(provider: str) -> str:
    # le nom d'origine est conservé pour Claude, pour retrouver la clé déjà enregistrée
    return "cvjuste-anthropic" if provider == "claude" else f"cvjuste-{provider}"


def _key_file(provider: str) -> Path:
    return app_dir() / (".api_key" if provider == "claude" else f".api_key_{provider}")


def get_api_key(provider: str = "claude") -> str:
    env = PROVIDERS.get(provider, {}).get("env")
    if env and os.environ.get(env, "").strip():
        return os.environ[env].strip()
    try:
        import keyring

        k = keyring.get_password(_service(provider), "api_key")
        if k:
            return k
    except Exception:
        pass
    p = _key_file(provider)
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def set_api_key(key: str, provider: str = "claude") -> str:
    """Range la clé dans le trousseau du système si possible. Retourne l'endroit utilisé."""
    key = key.strip()
    try:
        import keyring

        if key:
            keyring.set_password(_service(provider), "api_key", key)
        else:
            try:
                keyring.delete_password(_service(provider), "api_key")
            except Exception:
                pass
        return "trousseau du système"
    except Exception:
        p = _key_file(provider)
        if key:
            p.write_text(key, encoding="utf-8")
            try:
                os.chmod(p, 0o600)
            except Exception:
                pass
        elif p.exists():
            p.unlink()
        return str(p)
