"""Accès aux modèles : API Claude (Anthropic) ou Ollama en local.

Uniquement la bibliothèque standard (urllib) pour limiter les dépendances.
"""
from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request

from .config import Settings, get_api_key


class LLMError(RuntimeError):
    pass


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # évite l'erreur de certificats fréquente sur macOS

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _post(url: str, payload: dict, headers: dict, timeout: int) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"content-type": "application/json", **headers}, method="POST")
    try:
        ctx = _ssl_context() if url.startswith("https") else None
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        try:
            msg = json.loads(body).get("error", {})
            msg = msg.get("message", body) if isinstance(msg, dict) else msg
        except Exception:
            msg = body[:400]
        if e.code == 401:
            raise LLMError("Clé API refusée. Vérifie-la dans Réglages.") from e
        if e.code == 429:
            raise LLMError("Trop de requêtes ou crédit épuisé sur ton compte Anthropic. Réessaie dans un moment.") from e
        raise LLMError(f"Erreur {e.code} : {msg}") from e
    except urllib.error.URLError as e:
        if "11434" in url:
            raise LLMError("Ollama ne répond pas. Lance l'application Ollama (ou `ollama serve`) puis réessaie.") from e
        raise LLMError(f"Connexion impossible : {e.reason}") from e
    except TimeoutError as e:
        raise LLMError("Le modèle a mis trop de temps à répondre.") from e


def chat(settings: Settings, system: str, user: str, *, json_mode: bool = False, max_tokens: int = 8000, temperature: float = 0.6) -> str:
    if settings.provider == "ollama":
        payload = {
            "model": settings.ollama_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "options": {"temperature": temperature, "num_ctx": 16384},
        }
        if json_mode:
            payload["format"] = "json"
        data = _post(settings.ollama_url.rstrip("/") + "/api/chat", payload, {}, timeout=600)
        text = data.get("message", {}).get("content", "")
        # certains modèles « raisonnent » à voix haute avant de répondre
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()

    key = get_api_key()
    if not key:
        raise LLMError("Aucune clé API Anthropic. Ajoute-la dans Réglages, ou choisis Ollama.")
    payload = {
        "model": settings.claude_model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    try:
        data = _post("https://api.anthropic.com/v1/messages", payload, headers, timeout=300)
    except LLMError as e:
        # certains modèles récents n'acceptent plus le réglage de température
        if "temperature" not in str(e).lower():
            raise
        payload.pop("temperature", None)
        data = _post("https://api.anthropic.com/v1/messages", payload, headers, timeout=300)
    parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
    if data.get("stop_reason") == "max_tokens":
        raise LLMError("Réponse coupée (trop longue). Réessaie avec une réécriture plus légère.")
    return "".join(parts).strip()


def chat_json(settings: Settings, system: str, user: str, **kw) -> dict:
    """Demande du JSON, l'extrait même entouré de texte, et réessaie une fois si besoin."""
    raw = chat(settings, system, user, json_mode=True, **kw)
    try:
        return extract_json(raw)
    except ValueError:
        fix = chat(
            settings,
            "Tu convertis une réponse en JSON strictement valide. Réponds uniquement avec le JSON.",
            "Corrige ce contenu pour qu'il soit un JSON valide, sans rien changer au fond :\n\n" + raw,
            json_mode=True,
            temperature=0,
        )
        return extract_json(fix)


def extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    raise ValueError("JSON illisible dans la réponse du modèle")


def list_ollama_models(url: str) -> list[str]:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
        return sorted(m["name"] for m in data.get("models", []))
    except Exception:
        return []


def test_connection(settings: Settings) -> str:
    out = chat(settings, "Réponds en un mot.", "Dis simplement : ok", max_tokens=20, temperature=0)
    return out[:60] or "(réponse vide)"
