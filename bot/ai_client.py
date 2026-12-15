"""Cliente de IA com suporte principal ao Google Gemini e fallback para OpenAI / Groq."""

from __future__ import annotations

import logging
import requests

from bot.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
)

logger = logging.getLogger(__name__)


class AIClientError(RuntimeError):
    """Erro ao chamar provedor de IA."""


def _call_gemini(system_prompt: str, user_prompt: str) -> str:
    models_to_try = []
    for m in (GEMINI_MODEL, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"):
        if m and m not in models_to_try:
            models_to_try.append(m)

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.8,
            "maxOutputTokens": 2400,
        },
    }

    last_err = ""
    for model in models_to_try:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={GEMINI_API_KEY}"
        )
        resp = requests.post(url, json=payload, timeout=90)
        if resp.status_code == 404:
            last_err = f"Modelo {model} retornou HTTP 404"
            logger.warning("%s — tentando próximo modelo Gemini...", last_err)
            continue
        if resp.status_code != 200:
            raise AIClientError(f"Gemini ({model}) HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
            if not text:
                raise ValueError("Resposta vazia do Gemini")
            return text
        except (KeyError, IndexError, ValueError) as exc:
            raise AIClientError(f"Erro ao interpretar resposta do Gemini: {exc}") from exc

    raise AIClientError(f"Nenhum modelo Gemini respondeu: {last_err}")


def _call_openai_compatible(
    base_url: str, api_key: str, model: str, system_prompt: str, user_prompt: str
) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "temperature": 0.8,
        "max_tokens": 2400,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = requests.post(base_url, headers=headers, json=payload, timeout=90)
    if resp.status_code != 200:
        raise AIClientError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def generate_text(system_prompt: str, user_prompt: str) -> str:
    """Gera texto usando o provedor configurado em Secrets."""
    errors: list[str] = []

    if GEMINI_API_KEY:
        try:
            return _call_gemini(system_prompt, user_prompt)
        except Exception as exc:
            logger.warning("Falha no Gemini: %s", exc)
            errors.append(f"Gemini: {exc}")

    if OPENAI_API_KEY:
        try:
            return _call_openai_compatible(
                "https://api.openai.com/v1/chat/completions",
                OPENAI_API_KEY,
                OPENAI_MODEL,
                system_prompt,
                user_prompt,
            )
        except Exception as exc:
            logger.warning("Falha na OpenAI: %s", exc)
            errors.append(f"OpenAI: {exc}")

    if GROQ_API_KEY:
        try:
            return _call_openai_compatible(
                "https://api.groq.com/openai/v1/chat/completions",
                GROQ_API_KEY,
                GROQ_MODEL,
                system_prompt,
                user_prompt,
            )
        except Exception as exc:
            logger.warning("Falha no Groq: %s", exc)
            errors.append(f"Groq: {exc}")

    if not errors:
        raise AIClientError(
            "Nenhuma chave de IA configurada! Configure GEMINI_API_KEY (ou OPENAI_API_KEY / GROQ_API_KEY) nos GitHub Secrets."
        )
    raise AIClientError("Todos os provedores de IA falharam: " + " | ".join(errors))
