"""Geração de áudio calmo (MP3) via edge-tts com vozes diferentes por perfil."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import edge_tts

from bot.config import TMP_AUDIO_DIR
from bot.profiles import get_profile


def _clean_for_speech(text: str) -> str:
    """Remove emojis, hashtags e markdown para uma leitura limpa e calma."""
    cleaned = re.sub(r"#[a-zA-Z0-9_À-ÿ]+", "", text)
    cleaned = re.sub(r"[*_`~]+", "", cleaned)
    # Remove emojis e símbolos decorativos comuns
    cleaned = re.sub(
        r"[\U00010000-\U0010FFFF\u2600-\u27BF\uFE0F]",
        "",
        cleaned,
    )
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


async def _synthesize_async(
    text: str, output_path: Path, voice: str, rate: str, pitch: str
) -> None:
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
    )
    await communicate.save(str(output_path))


def generate_audio_file(text: str, profile_key: str, entry_id: int) -> Path:
    """Gera arquivo MP3 temporário com a voz do perfil e retorna o caminho."""
    TMP_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    profile = get_profile(profile_key)
    speech_text = _clean_for_speech(text)
    if not speech_text:
        speech_text = "Mensagem vazia."

    output_path = TMP_AUDIO_DIR / f"audio_{entry_id:03d}_{profile['key']}.mp3"
    asyncio.run(
        _synthesize_async(
            text=speech_text,
            output_path=output_path,
            voice=profile["voice"],
            rate=profile["voice_rate"],
            pitch=profile["voice_pitch"],
        )
    )
    return output_path
