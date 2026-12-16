"""Configurações centrais do Bot Bíblico JP."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
CONFIG_FILE = DATA_DIR / "config.json"
MEMORY_FILE = DATA_DIR / "memory.json"
TMP_AUDIO_DIR = ROOT_DIR / "tmp_audio"

TIMEZONE = ZoneInfo("America/Sao_Paulo")

TELEGRAM_BOT_TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
GEMINI_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-3.6-flash").strip() or "gemini-3.6-flash"
OPENAI_API_KEY = (os.getenv("OPENAI_API_KEY") or "").strip()
OPENAI_MODEL = (os.getenv("OPENAI_MODEL") or "gpt-4o-mini").strip() or "gpt-4o-mini"
GROQ_API_KEY = (os.getenv("GROQ_API_KEY") or "").strip()
GROQ_MODEL = (os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile").strip() or "llama-3.3-70b-versatile"
OPENROUTER_API_KEY = (os.getenv("OPENROUTER_API_KEY") or "").strip()
OPENROUTER_MODEL = (os.getenv("OPENROUTER_MODEL") or "meta-llama/llama-3.3-70b-instruct:free").strip() or "meta-llama/llama-3.3-70b-instruct:free"

ENV_GROUP_ID = (os.getenv("TELEGRAM_GROUP_ID") or "").strip()
ENV_JEFF_CHAT_ID = (os.getenv("TELEGRAM_JEFF_CHAT_ID") or "").strip()


def now_brt() -> datetime:
    """Retorna a data/hora atual no fuso de Brasília (America/Sao_Paulo)."""
    return datetime.now(TIMEZONE)


def load_bot_config() -> dict:
    """Carrega data/config.json mesclando overrides de variáveis de ambiente."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    default = {
        "group_id": None,
        "jeff_private_chat_id": None,
        "topics": {},
        "clean_chat": True,
        "group_schedules": {},
    }
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            default.update(data)
        except json.JSONDecodeError:
            pass

    if ENV_GROUP_ID and not default.get("group_id"):
        try:
            default["group_id"] = int(ENV_GROUP_ID)
        except ValueError:
            pass

    if ENV_JEFF_CHAT_ID and not default.get("jeff_private_chat_id"):
        try:
            default["jeff_private_chat_id"] = int(ENV_JEFF_CHAT_ID)
        except ValueError:
            pass

    return default


def save_bot_config(cfg: dict) -> None:
    """Salva data/config.json formatado."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
