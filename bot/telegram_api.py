"""Wrapper leve e confiável para a Telegram Bot API."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import requests

from bot.config import TELEGRAM_BOT_TOKEN

logger = logging.getLogger(__name__)

MAX_TELEGRAM_CHARS = 3950


class TelegramAPIError(RuntimeError):
    """Erro na chamada da API do Telegram."""


class TelegramAPI:
    def __init__(self, token: str | None = None) -> None:
        self.token = (token or TELEGRAM_BOT_TOKEN).strip()
        if not self.token:
            raise TelegramAPIError("TELEGRAM_BOT_TOKEN não configurado.")
        self.base_url = f"https://api.telegram.org/bot{self.token}"

    def _call(self, method: str, payload: dict[str, Any] | None = None, files: Any = None) -> Any:
        url = f"{self.base_url}/{method}"
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                if files:
                    resp = requests.post(url, data=payload or {}, files=files, timeout=90)
                else:
                    resp = requests.post(url, json=payload or {}, timeout=45)
                break
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < 2 and not files:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise TelegramAPIError(f"{method} erro de conexão: {exc}") from exc
        else:
            raise TelegramAPIError(f"{method} erro de conexão: {last_exc}")

        try:
            data = resp.json()
        except ValueError as exc:
            raise TelegramAPIError(f"{method} HTTP {resp.status_code}: {resp.text[:250]}") from exc
        if not data.get("ok"):
            raise TelegramAPIError(f"{method} falhou: {data.get('description', data)}")
        return data.get("result")

    def delete_webhook(self, drop_pending_updates: bool = False) -> bool:
        """Remove um webhook ativo (o bot lê mensagens por getUpdates, que não funciona com webhook)."""
        return bool(self._call("deleteWebhook", {"drop_pending_updates": drop_pending_updates}))

    def get_updates(self, offset: int = 0, limit: int = 50) -> list[dict]:
        payload = {
            "offset": offset,
            "limit": limit,
            "timeout": 0,
            "allowed_updates": ["message", "callback_query"],
        }
        try:
            return self._call("getUpdates", payload)
        except TelegramAPIError as exc:
            # Conflito com webhook: remove o webhook (sem apagar mensagens pendentes) e tenta de novo uma vez.
            if "webhook is active" not in str(exc).lower():
                raise
            logger.warning("Webhook ativo no bot; removendo para voltar a usar getUpdates.")
            self.delete_webhook(drop_pending_updates=False)
            return self._call("getUpdates", payload)

    def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        message_thread_id: int | None = None,
        reply_markup: dict | None = None,
        parse_mode: str | None = None,
    ) -> dict:
        """Envia mensagem dividindo automaticamente se passar do limite do Telegram."""
        chunks = split_text_for_telegram(text)
        last_result: dict = {}
        for idx, chunk in enumerate(chunks):
            is_last = idx == len(chunks) - 1
            payload: dict[str, Any] = {
                "chat_id": chat_id,
                "text": chunk,
                "disable_web_page_preview": True,
            }
            if message_thread_id:
                payload["message_thread_id"] = message_thread_id
            if parse_mode:
                payload["parse_mode"] = parse_mode
            if is_last and reply_markup:
                payload["reply_markup"] = reply_markup

            try:
                last_result = self._call("sendMessage", payload)
            except TelegramAPIError as exc:
                # Se falhar por parse_mode (ex: caractere especial Markdown), reenvia em texto puro
                if parse_mode and "parse" in str(exc).lower():
                    payload.pop("parse_mode", None)
                    last_result = self._call("sendMessage", payload)
                else:
                    raise
        return last_result

    def send_audio(
        self,
        chat_id: int,
        audio_path: Path,
        *,
        title: str,
        performer: str,
        caption: str = "",
        message_thread_id: int | None = None,
    ) -> dict:
        payload: dict[str, Any] = {
            "chat_id": str(chat_id),
            "title": title[:64],
            "performer": performer[:64],
        }
        if caption:
            payload["caption"] = caption[:1024]
        if message_thread_id:
            payload["message_thread_id"] = str(message_thread_id)

        with audio_path.open("rb") as audio_file:
            return self._call(
                "sendAudio",
                payload=payload,
                files={"audio": (audio_path.name, audio_file, "audio/mpeg")},
            )

    def create_forum_topic(self, chat_id: int, name: str) -> dict:
        return self._call("createForumTopic", {"chat_id": chat_id, "name": name[:128]})

    def answer_callback_query(self, callback_query_id: str, text: str = "") -> None:
        payload: dict[str, Any] = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text[:200]
        try:
            self._call("answerCallbackQuery", payload)
        except TelegramAPIError as exc:
            logger.debug("Ignorando erro em answerCallbackQuery: %s", exc)

    def set_my_commands(self, commands: list[dict[str, str]]) -> None:
        self._call("setMyCommands", {"commands": commands})


def split_text_for_telegram(text: str, max_len: int = MAX_TELEGRAM_CHARS) -> list[str]:
    """Divide textos longos em blocos limpos respeitando parágrafos."""
    text = text.strip()
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    current = ""
    for para in text.split("\n\n"):
        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= max_len:
            current = candidate
        else:
            if current:
                chunks.append(current)
            if len(para) <= max_len:
                current = para
            else:
                # Parágrafo gigante: quebra por linhas/espaços
                while len(para) > max_len:
                    cut = para.rfind(" ", 0, max_len)
                    if cut <= 0:
                        cut = max_len
                    chunks.append(para[:cut].strip())
                    para = para[cut:].strip()
                current = para
    if current:
        chunks.append(current)
    return chunks
