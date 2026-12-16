"""Orquestração de entrega, formatação #001, botões rápidos, áudio e arquivamento nos Tópicos."""

from __future__ import annotations

import logging
import random

from bot.ai_client import generate_text
from bot.audio import generate_audio_file
from bot.config import load_bot_config
from bot.memory import BotMemory
from bot.profiles import get_profile
from bot.telegram_api import TelegramAPI, TelegramAPIError
from bot.topics import TOPICS_BY_KEY, build_hashtags, resolve_archive_topic_key

logger = logging.getLogger(__name__)


def make_action_buttons(
    entry_id: int,
    profile_key: str,
    topic_key: str,
    next_journey: tuple[str, str, int] | None = None,
) -> dict:
    """Botões de velocidade abaixo de toda resposta (+ Próximo Dia em jornadas)."""
    rows: list[list[dict]] = []
    if next_journey:
        kind, subject, next_day = next_journey
        # callback_data tem limite de 64 bytes no Telegram
        cb_data = f"jnext:{kind}:{subject[:42]}"
        rows.append([{"text": f"⏭️ Próximo Dia (Dia {next_day}/7)", "callback_data": cb_data}])

    rows.append(
        [
            {"text": "🎧 Gerar Áudio", "callback_data": f"audio:{entry_id}"},
            {"text": "⭐ Favoritar", "callback_data": f"fav:{entry_id}"},
        ]
    )
    rows.append(
        [
            {"text": "🔁 Outro Tema", "callback_data": f"next:{profile_key}"},
            {"text": "📁 Ver Playlist", "callback_data": f"playlist:{topic_key}"},
        ]
    )
    return {"inline_keyboard": rows}


def format_entry_message(entry: dict) -> str:
    """Formata cabeçalho padronizado (#001 | data - perfil - tema + hashtags) + conteúdo."""
    profile = get_profile(entry["profile"])
    header = (
        f"#{entry['id']:03d} | {entry['date']} - {profile['name']} - {entry['theme']}\n"
        f"{entry['hashtags']}\n"
        f"{'─' * 28}\n\n"
    )
    return header + entry["text"].strip()


def generate_and_deliver(
    *,
    api: TelegramAPI,
    memory: BotMemory,
    system_prompt: str,
    user_prompt: str,
    profile_key: str,
    mode: str,
    theme: str,
    target_chat_id: int,
    target_thread_id: int | None = None,
    archive_to_group: bool = True,
    force_topic_key: str | None = None,
    next_journey: tuple[str, str, int] | None = None,
) -> dict:
    """Gera o conteúdo com IA, registra na memória, envia ao destino e arquiva sem duplicação."""
    raw_text = generate_text(system_prompt, user_prompt)
    topic_key = force_topic_key or resolve_archive_topic_key(mode, theme, profile_key)
    hashtags = build_hashtags(profile_key, theme, mode, topic_key)

    entry = memory.add_entry(
        profile=profile_key,
        mode=mode,
        theme=theme,
        topic_key=topic_key,
        hashtags=hashtags,
        text=raw_text,
    )

    full_message = format_entry_message(entry)
    buttons = make_action_buttons(
        entry["id"], profile_key, topic_key, next_journey=next_journey
    )

    # 1. Envia resposta principal onde foi pedido (ou no Versículo do Dia / Privado)
    api.send_message(
        chat_id=target_chat_id,
        text=full_message,
        message_thread_id=target_thread_id,
        reply_markup=buttons,
    )

    # 2. Arquiva automaticamente 1 cópia organizada na pasta certa do grupo + Oração em 🙏 Orações
    if archive_to_group:
        _archive_entry(
            api=api,
            entry=entry,
            full_message=full_message,
            buttons=buttons,
            origin_chat_id=target_chat_id,
            origin_thread_id=target_thread_id,
        )

    return entry


def _archive_entry(
    *,
    api: TelegramAPI,
    entry: dict,
    full_message: str,
    buttons: dict,
    origin_chat_id: int,
    origin_thread_id: int | None,
) -> None:
    cfg = load_bot_config()
    group_id = cfg.get("group_id")
    topics: dict = cfg.get("topics", {})
    if not group_id or not topics:
        return

    # Modo Chat Limpo (padrao): nao espalha copias em 19 topicos; deixa Maíra, Maria Luísa e Jeff limpos e demais agrupados
    if cfg.get("clean_chat", True):
        clean_key = entry["profile"] if entry["profile"] in ("maira", "marialuisa", "jeff") else "versiculo_dia"
        target_tid = topics.get(clean_key) or topics.get("versiculo_dia")
        if target_tid and not (group_id == origin_chat_id and target_tid == origin_thread_id):
            try:
                api.send_message(
                    chat_id=group_id,
                    text=full_message,
                    message_thread_id=target_tid,
                    reply_markup=buttons,
                )
            except TelegramAPIError as exc:
                logger.warning("Não foi possível arquivar no modo limpo (%s): %s", clean_key, exc)
        return

    archive_thread_id = topics.get(entry["topic_key"])
    # Só arquiva na pasta do tema se não for exatamente o mesmo tópico onde já foi enviado
    if archive_thread_id and not (
        group_id == origin_chat_id and archive_thread_id == origin_thread_id
    ):
        try:
            api.send_message(
                chat_id=group_id,
                text=full_message,
                message_thread_id=archive_thread_id,
                reply_markup=buttons,
            )
        except TelegramAPIError as exc:
            logger.warning("Não foi possível arquivar no tópico %s: %s", entry["topic_key"], exc)

    # Arquiva a oração curta no tópico 🙏 Orações (para achar rápido)
    prayer = entry.get("prayer", "").strip()
    prayer_thread_id = topics.get("oracoes")
    if prayer and prayer_thread_id and not (
        group_id == origin_chat_id and prayer_thread_id == origin_thread_id
    ):
        profile = get_profile(entry["profile"])
        prayer_msg = (
            f"#{entry['id']:03d} | {entry['date']} - {profile['name']} - {entry['theme']}\n"
            f"{entry['hashtags']}\n\n"
            f"{prayer}"
        )
        try:
            api.send_message(
                chat_id=group_id,
                text=prayer_msg,
                message_thread_id=prayer_thread_id,
            )
        except TelegramAPIError as exc:
            logger.warning("Não foi possível arquivar oração: %s", exc)


def send_audio_for_entry(
    *,
    api: TelegramAPI,
    entry: dict,
    chat_id: int,
    thread_id: int | None = None,
    archive_to_group: bool = True,
) -> None:
    """Gera o áudio MP3 com a voz do perfil, envia no chat atual e arquiva em 🎧 Áudios."""
    profile = get_profile(entry["profile"])
    audio_path = generate_audio_file(entry["text"], entry["profile"], entry["id"])
    title = f"#{entry['id']:03d} - {entry['theme']}"
    caption = (
        f"🎧 #{entry['id']:03d} | {entry['date']} - {profile['name']} - {entry['theme']}\n"
        f"{entry['hashtags']}"
    )

    try:
        api.send_audio(
            chat_id=chat_id,
            audio_path=audio_path,
            title=title,
            performer=f"Bot Bíblico JP ({profile['name']})",
            caption=caption,
            message_thread_id=thread_id,
        )

        # Arquiva 1 cópia no tópico 🎧 Áudios (sem duplicar se já estiver nele, e respeitando privado das 23h)
        if archive_to_group:
            cfg = load_bot_config()
            group_id = cfg.get("group_id")
            audio_thread_id = cfg.get("topics", {}).get("audios")
            if group_id and audio_thread_id and not (
                group_id == chat_id and audio_thread_id == thread_id
            ):
                try:
                    api.send_audio(
                        chat_id=group_id,
                        audio_path=audio_path,
                        title=title,
                        performer=f"Bot Bíblico JP ({profile['name']})",
                        caption=caption,
                        message_thread_id=audio_thread_id,
                    )
                except TelegramAPIError as exc:
                    logger.warning("Falha ao arquivar áudio no tópico 🎧 Áudios: %s", exc)
    finally:
        if audio_path.exists():
            try:
                audio_path.unlink()
            except OSError:
                pass


def archive_favorite_to_group(api: TelegramAPI, entry: dict) -> bool:
    """Envia 1 cópia da mensagem favoritada para o tópico ⭐ Favoritos."""
    cfg = load_bot_config()
    group_id = cfg.get("group_id")
    fav_thread_id = cfg.get("topics", {}).get("favoritos")
    if not group_id or not fav_thread_id:
        return False
    buttons = make_action_buttons(entry["id"], entry["profile"], entry["topic_key"])
    try:
        api.send_message(
            chat_id=group_id,
            text="⭐ *FAVORITO DA FAMÍLIA*\n\n" + format_entry_message(entry),
            message_thread_id=fav_thread_id,
            reply_markup=buttons,
        )
        return True
    except TelegramAPIError as exc:
        logger.warning("Falha ao arquivar em ⭐ Favoritos: %s", exc)
        return False


def should_include_rare_challenge() -> bool:
    """Chance rara (10%) de incluir desafio na roleta automática."""
    return random.random() < 0.10


def format_playlist_response(entries: list[dict], query: str = "") -> tuple[str, dict | None]:
    """Monta a lista dos últimos 10 itens com botões clicáveis #001, #002..."""
    header = (
        f"📁 *Playlist Bíblica JP*"
        + (f" — Filtro: _{query}_" if query else " — Últimos 10")
        + "\n\n"
    )
    if not entries:
        return header + "Nenhum registro encontrado ainda para esse filtro.", None

    lines = [header]
    buttons_row: list[dict] = []
    keyboard: list[list[dict]] = []

    for e in entries:
        profile = get_profile(e["profile"])
        topic_label = TOPICS_BY_KEY.get(e.get("topic_key", ""), "")
        lines.append(
            f"• *#{e['id']:03d}* | {e['date']} - {profile['name']} - {e['theme']}"
            + (f" ({topic_label})" if topic_label else "")
        )
        buttons_row.append(
            {"text": f"#{e['id']:03d}", "callback_data": f"view:{e['id']}"}
        )
        if len(buttons_row) == 5:
            keyboard.append(buttons_row)
            buttons_row = []

    if buttons_row:
        keyboard.append(buttons_row)

    lines.append("\n👇 Clique no número abaixo para abrir a mensagem completa:")
    return "\n".join(lines), {"inline_keyboard": keyboard}
