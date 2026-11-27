"""Accès aux modèles : Claude, API compatibles OpenAI (OpenAI, Mistral, DeepSeek, OpenRouter,
Groq, LM Studio…), Google Gemini et Ollama en local.

Uniquement la bibliothèque standard (urllib) pour limiter les dépendances.
"""
from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request

from .config import PROVIDERS, Settings, get_api_key


class LLMError(RuntimeError):
    pass


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # évite l'erreur de certificats fréquente sur macOS

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _request(url: str, payload: dict | None, headers: dict, timeout: int, label: str) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"content-type": "application/json", "user-agent": "CVJuste/1.1", **headers},
                                 method="POST" if payload is not None else "GET")
    try:
        ctx = _ssl_context() if url.startswith("https") else None
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        try:
            j = json.loads(body)
            err = j[0].get("error", j) if isinstance(j, list) else j.get("error", j)
            msg = err.get("message", body) if isinstance(err, dict) else str(err)
        except Exception:
            msg = body[:400]
        if e.code in (401, 403):
            raise LLMError(f"{label} refuse la clé API ({e.code}). Vérifie-la dans Réglages.\n{msg[:200]}") from e
        if e.code == 402:
            raise LLMError(f"{label} : crédit insuffisant sur ton compte.") from e
        if e.code == 429:
            raise LLMError(f"{label} : trop de requêtes, limite gratuite atteinte ou crédit épuisé. Réessaie dans un moment.\n{msg[:200]}") from e
        if e.code == 404:
            raise LLMError(f"{label} : modèle ou adresse introuvable. Clique sur « Lister les modèles » dans Réglages.\n{msg[:200]}") from e
        raise LLMError(f"{label}, erreur {e.code} : {msg[:400]}") from e
    except urllib.error.URLError as e:
        if "11434" in url:
            raise LLMError("Ollama ne répond pas. Lance l'application Ollama (ou `ollama serve`) puis réessaie.") from e
        raise LLMError(f"Connexion impossible à {label} : {e.reason}") from e
    except TimeoutError as e:
        raise LLMError(f"{label} a mis trop de temps à répondre.") from e


def _post_adaptive(url: str, payload: dict, headers: dict, timeout: int, label: str, fallbacks: list[tuple[str, callable]]) -> dict:
    """Envoie la requête ; si le serveur refuse un paramètre (température, format JSON…), l'adapte et réessaie."""
    for _ in range(len(fallbacks) + 1):
        try:
            return _request(url, payload, headers, timeout, label)
        except LLMError as e:
            text = str(e).lower()
            for word, fix in fallbacks:
                if word in text and fix(payload):
                    break
            else:
                raise
    return _request(url, payload, headers, timeout, label)


def _strip_think(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def chat(settings: Settings, system: str, user: str, *, json_mode: bool = False, max_tokens: int = 8000, temperature: float = 0.6) -> str:
    p = settings.provider
    meta = PROVIDERS.get(p, PROVIDERS["claude"])
    kind, label = meta["kind"], meta["label"]
    model = settings.model_for()
    base = settings.url_for()
    if not model:
        raise LLMError(f"Aucun modèle choisi pour {label}. Ouvre Réglages et clique sur « Lister les modèles ».")
    key = get_api_key(p)
    if kind in ("anthropic", "gemini") or (kind == "openai" and p != "custom"):
        if not key:
            raise LLMError(f"Aucune clé API pour {label}. Ajoute-la dans Réglages (elle se crée sur {meta['key_site']}).")

    # ---------------------------------------------------------------- Ollama
    if kind == "ollama":
        payload = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                   "stream": False, "options": {"temperature": temperature, "num_ctx": 16384}}
        if json_mode:
            payload["format"] = "json"
        data = _request(base + "/api/chat", payload, {}, 600, label)
        return _strip_think(data.get("message", {}).get("content", ""))

    # ---------------------------------------------------------------- Claude
    if kind == "anthropic":
        payload = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "system": system,
                   "messages": [{"role": "user", "content": user}]}
        data = _post_adaptive(base + "/messages", payload, {"x-api-key": key, "anthropic-version": "2023-06-01"}, 300, label,
                              [("temperature", lambda pl: pl.pop("temperature", None) is not None)])
        if data.get("stop_reason") == "max_tokens":
            raise LLMError("Réponse coupée (trop longue). Réessaie avec une réécriture plus légère.")
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()

    # ---------------------------------------------------------------- Gemini
    if kind == "gemini":
        gen = {"temperature": temperature, "maxOutputTokens": max(max_tokens, 16000)}
        if json_mode:
            gen["responseMimeType"] = "application/json"
        payload = {"systemInstruction": {"parts": [{"text": system}]},
                   "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": gen}
        name = model if model.startswith("models/") else f"models/{model}"
        data = _post_adaptive(f"{base}/{name}:generateContent", payload, {"x-goog-api-key": key}, 300, label,
                              [("responsemimetype", lambda pl: pl["generationConfig"].pop("responseMimeType", None) is not None),
                               ("temperature", lambda pl: pl["generationConfig"].pop("temperature", None) is not None)])
        cands = data.get("candidates") or []
        if not cands:
            reason = data.get("promptFeedback", {}).get("blockReason", "réponse vide")
            raise LLMError(f"Gemini n'a rien renvoyé ({reason}).")
        if cands[0].get("finishReason") == "MAX_TOKENS":
            raise LLMError("Réponse coupée (trop longue). Réessaie avec une réécriture plus légère.")
        parts = cands[0].get("content", {}).get("parts", [])
        return _strip_think("".join(pt.get("text", "") for pt in parts if not pt.get("thought")))

    # ---------------------------------------------------------------- compatible OpenAI
    headers = {"authorization": f"Bearer {key}"} if key else {}
    if p == "openrouter":
        headers.update({"http-referer": "https://github.com/respectcommunitycontact-ux/cvjuste", "x-title": "CV Juste"})
    payload = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "temperature": temperature}
    # OpenAI a renommé max_tokens ; les autres services gardent l'ancien nom
    payload["max_completion_tokens" if p == "openai" else "max_tokens"] = max_tokens
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    def swap_max(pl):
        if "max_tokens" in pl:
            pl["max_completion_tokens"] = pl.pop("max_tokens")
            return True
        if "max_completion_tokens" in pl:
            pl["max_tokens"] = pl.pop("max_completion_tokens")
            return True
        return False

    data = _post_adaptive(base + "/chat/completions", payload, headers, 300, label, [
        ("temperature", lambda pl: pl.pop("temperature", None) is not None),
        ("response_format", lambda pl: pl.pop("response_format", None) is not None),
        ("json_object", lambda pl: pl.pop("response_format", None) is not None),
        ("max_tokens", swap_max),
        ("max_completion_tokens", swap_max),
    ])
    choices = data.get("choices") or []
    if not choices:
        raise LLMError(f"{label} n'a rien renvoyé : {str(data)[:200]}")
    if choices[0].get("finish_reason") == "length":
        raise LLMError("Réponse coupée (trop longue). Réessaie avec une réécriture plus légère, ou un autre modèle.")
    content = choices[0].get("message", {}).get("content") or ""
    if isinstance(content, list):
        content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
    return _strip_think(content)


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
    text = (text or "").strip()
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


def list_models(settings: Settings, provider: str | None = None, key: str | None = None, url: str | None = None) -> list[str]:
    """Modèles disponibles sur le compte. Lève LLMError si le service refuse."""
    p = provider or settings.provider
    meta = PROVIDERS[p]
    kind, label = meta["kind"], meta["label"]
    base = (url or settings.url_for(p)).rstrip("/")
    key = key if key is not None else get_api_key(p)
    if kind == "ollama":
        data = _request(base + "/api/tags", None, {}, 8, label)
        return sorted(m["name"] for m in data.get("models", []))
    if kind == "anthropic":
        data = _request(base + "/models?limit=100", None, {"x-api-key": key, "anthropic-version": "2023-06-01"}, 20, label)
        return [m["id"] for m in data.get("data", [])]
    if kind == "gemini":
        data = _request(base + "/models?pageSize=200", None, {"x-goog-api-key": key}, 20, label)
        out = [m["name"].removeprefix("models/") for m in data.get("models", [])
               if "generateContent" in m.get("supportedGenerationMethods", [])]
        return sorted(out, reverse=True)
    headers = {"authorization": f"Bearer {key}"} if key else {}
    data = _request(base + "/models", None, headers, 20, label)
    items = data.get("data", data if isinstance(data, list) else [])
    ids = [m.get("id", "") for m in items if isinstance(m, dict)]
    skip = ("embed", "whisper", "tts", "dall-e", "image", "audio", "moderation", "transcribe", "realtime", "search", "ocr", "guard")
    return sorted({i for i in ids if i and not any(s in i.lower() for s in skip)})


def list_ollama_models(url: str) -> list[str]:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
        return sorted(m["name"] for m in data.get("models", []))
    except Exception:
        return []


def test_connection(settings: Settings) -> str:
    out = chat(settings, "Réponds en un mot.", "Dis simplement : ok", max_tokens=2000, temperature=0)
    return out[:60] or "(réponse vide)"
