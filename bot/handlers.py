"""Processamento de comandos e botões inline do Telegram."""

from __future__ import annotations

import logging
import re

from bot import prompts
from bot.config import load_bot_config, save_bot_config
from bot.memory import BotMemory
from bot.profiles import get_profile
from bot.service import (
    archive_favorite_to_group,
    format_entry_message,
    format_playlist_response,
    generate_and_deliver,
    make_action_buttons,
    send_audio_for_entry,
    should_include_rare_challenge,
)
from bot.telegram_api import TelegramAPI, TelegramAPIError
from bot.topics import TOPICS_BY_KEY, TOPICS_SPEC

logger = logging.getLogger(__name__)

BOT_COMMANDS_MENU = [
    {"command": "jeff", "description": "Roleta automática — Jeff (Homem)"},
    {"command": "maira", "description": "Roleta automática — Maíra (Mulher)"},
    {"command": "marialuisa", "description": "Roleta automática — Maria Luísa (Criança)"},
    {"command": "sermao", "description": "Sermão 4-5 min (ex: /sermao prosperidade)"},
    {"command": "personagem", "description": "Estudo completo (ex: /personagem Davi)"},
    {"command": "conhecer", "description": "Estudo 7 dias de personagem"},
    {"command": "pergunta", "description": "Pergunta livre pra Bíblia"},
    {"command": "perguntaoculta", "description": "Pergunta que quase ninguém faz"},
    {"command": "detalhe", "description": "1 detalhe pequeno que 99% não vê"},
    {"command": "meconfronta", "description": "Pergunta direta que obriga a pensar"},
    {"command": "conexao", "description": "Mostra como 3 versículos se ligam"},
    {"command": "espelho", "description": "Puxão de orelha com amor"},
    {"command": "jornada", "description": "Jornada de 7 dias sobre um tema"},
    {"command": "bomdia", "description": "Mensagem leve pra começar o dia"},
    {"command": "boanoite", "description": "Mensagem calma pra desligar a mente"},
    {"command": "desafio", "description": "Desafio prático de 2 minutos"},
    {"command": "audio", "description": "Gera áudio da última mensagem"},
    {"command": "playlist", "description": "Ver playlist (ex: /playlist prosperidade)"},
    {"command": "favoritos", "description": "Ver mensagens favoritadas da família"},
    {"command": "resumo", "description": "Resumo da semana da família"},
    {"command": "historico", "description": "Ver o que já foi visto e o que falta"},
    {"command": "criarplaylist", "description": "Cria todas as pastas (Tópicos) no grupo"},
    {"command": "privado", "description": "Registra o privado do Jeff pras 23h00"},
]

HELP_TEXT = """📖 *Bot Bíblico JP — Guia Rápido*

*Perfis (Roleta Automática):*
• /jeff — Homem (direto, papo reto)
• /maira — Mulher (acolhedor, força e valor)
• /marialuisa — Criança (100% linguagem infantil)

*Estudo e Pesquisa (use no tópico 🔎 Pesquisar):*
• /sermao [tema] — Sermão de 4 a 5 min
• /personagem [nome] — História e padrão de vida
• /conhecer [nome] — Estudo profundo em 7 dias
• /jornada [tema] — Jornada de 7 dias no mesmo tema
• /pergunta [sua pergunta] — Pergunta livre
• /perguntaoculta — Pergunta que evolui a mente
• /detalhe — 1 detalhe pequeno que 99% não vê
• /meconfronta — Pergunta que obriga a pensar
• /conexao [versículo] — Liga 3 versículos
• /espelho — Puxão de orelha com amor
• /bomdia | /boanoite | /desafio

*Áudio, Memória e Organização:*
• /audio — Áudio calmo da última mensagem (voz própria por perfil)
• /playlist [filtro] — Últimos 10 (ex: `/playlist prosperidade`, `/playlist jeff`)
• /favoritos — Mensagens favoritadas da família
• /resumo — Resumo dos últimos 7 dias da família
• /historico — Contagem por pessoa, último tema e o que falta

*Configuração Inicial (1 vez só):*
• No grupo com Tópicos ativados (bot como admin): envie /criarplaylist
• No chat privado do Jeff (para a mensagem das 23h00): envie /privado"""


def _parse_command(text: str) -> tuple[str, str]:
    """Extrai (comando_sem_barra, argumentos) ignorando @NomeDoBot."""
    text = (text or "").strip()
    if not text.startswith("/"):
        return "", ""
    parts = text.split(maxsplit=1)
    cmd = parts[0][1:].split("@")[0].lower().strip()
    args = parts[1].strip() if len(parts) > 1 else ""
    return cmd, args


def _detect_profile_from_args_or_topic(
    args: str, thread_id: int | None
) -> tuple[str, str]:
    """Detecta se o usuário especificou um perfil no início ou está no tópico de um perfil."""
    cfg = load_bot_config()
    topics = cfg.get("topics", {})
    default_profile = "jeff"
    if thread_id:
        for pkey in ("jeff", "maira", "marialuisa"):
            if topics.get(pkey) == thread_id:
                default_profile = pkey
                break

    if not args:
        return default_profile, ""

    first_word = args.split()[0].lower()
    if first_word in ("jeff", "maira", "maíra", "marialuisa"):
        rest = args[len(args.split()[0]):].strip()
        return get_profile(first_word)["key"], rest
    return default_profile, args


def handle_update(api: TelegramAPI, memory: BotMemory, update: dict) -> None:
    """Processa um único update (mensagem ou clique de botão)."""
    if "callback_query" in update:
        _handle_callback(api, memory, update["callback_query"])
        return

    message = update.get("message")
    if not message:
        return

    text = message.get("text", "")
    cmd, args = _parse_command(text)
    if not cmd:
        return

    chat = message.get("chat", {})
    chat_id = int(chat["id"])
    chat_type = chat.get("type", "")
    thread_id = message.get("message_thread_id")

    logger.info("Comando recebido: /%s args='%s' chat=%s thread=%s", cmd, args, chat_id, thread_id)

    try:
        _dispatch_command(api, memory, cmd, args, chat_id, chat_type, thread_id)
    except Exception as exc:
        logger.exception("Erro ao processar /%s: %s", cmd, exc)
        try:
            api.send_message(
                chat_id=chat_id,
                text=(
                    f"⚠️ Tive uma instabilidade temporária ao processar /{cmd}. "
                    "Tente novamente em alguns instantes — os detalhes técnicos ficaram registrados nos logs."
                ),
                message_thread_id=thread_id,
            )
        except Exception:
            logger.warning("Não foi possível enviar mensagem de erro ao chat %s", chat_id)


def _dispatch_command(
    api: TelegramAPI,
    memory: BotMemory,
    cmd: str,
    args: str,
    chat_id: int,
    chat_type: str,
    thread_id: int | None,
) -> None:
    if cmd in ("start", "ajuda", "help"):
        api.send_message(chat_id, HELP_TEXT, message_thread_id=thread_id, parse_mode="Markdown")
        return

    if cmd in ("config", "menu", "grupos"):
        _send_group_config_menu(api, chat_id, thread_id)
        return

    if cmd == "privado":
        if chat_type != "private":
            api.send_message(
                chat_id,
                "⚠️ Envie /privado diretamente no *chat privado* com o bot (não no grupo) para ativar a mensagem das 23h00 do Jeff.",
                message_thread_id=thread_id,
                parse_mode="Markdown",
            )
            return
        cfg = load_bot_config()
        cfg["jeff_private_chat_id"] = chat_id
        save_bot_config(cfg)
        api.send_message(
            chat_id,
            "✅ Privado do Jeff registrado com sucesso!\n"
            "Todo dia às *23h00* a mensagem profunda virá só aqui no seu privado.",
            parse_mode="Markdown",
        )
        return

    if cmd == "criarplaylist":
        _handle_criarplaylist(api, chat_id, chat_type, thread_id)
        return

    if cmd == "historico":
        report = memory.build_history_report()
        api.send_message(chat_id, report, message_thread_id=thread_id, parse_mode="Markdown")
        return

    if cmd == "playlist":
        entries = memory.query_playlist(args, limit=10)
        text, kb = format_playlist_response(entries, args)
        api.send_message(
            chat_id, text, message_thread_id=thread_id, reply_markup=kb, parse_mode="Markdown"
        )
        return

    if cmd == "favoritos":
        entries = memory.get_favorite_entries(limit=10)
        text, kb = format_playlist_response(entries, "⭐ Favoritos")
        api.send_message(
            chat_id, text, message_thread_id=thread_id, reply_markup=kb, parse_mode="Markdown"
        )
        return

    if cmd == "resumo":
        entries = memory.get_entries_last_days(days=7)
        sys_p, usr_p = prompts.build_weekly_summary_prompt(entries)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key="jeff_maira",
            mode="resumo",
            theme="Resumo Semanal da Família JP",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="versiculo_dia",
        )
        return

    if cmd == "audio":
        entry = None
        if args.strip().lstrip("#").isdigit():
            entry = memory.get_entry(int(args.strip().lstrip("#")))
        if not entry:
            entry = memory.get_last_entry()
        if not entry:
            api.send_message(
                chat_id,
                "Ainda não há nenhuma mensagem gerada para transformar em áudio. Envie /jeff, /maira ou /marialuisa primeiro.",
                message_thread_id=thread_id,
            )
            return
        send_audio_for_entry(api=api, entry=entry, chat_id=chat_id, thread_id=thread_id)
        return

    # Perfis diretos: /jeff, /maira, /marialuisa
    if cmd in ("jeff", "maira", "marialuisa"):
        theme = args.strip() or memory.pick_theme(cmd)
        sys_p, usr_p = prompts.build_roulette_prompt(
            profile_key=cmd,
            theme=theme,
            include_rare_challenge=should_include_rare_challenge(),
        )
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=cmd,
            mode="roleta",
            theme=theme,
            target_chat_id=chat_id,
            target_thread_id=thread_id,
        )
        return

    profile_key, clean_args = _detect_profile_from_args_or_topic(args, thread_id)

    if cmd == "sermao":
        theme = clean_args or memory.pick_theme(profile_key)
        sys_p, usr_p = prompts.build_sermon_prompt(theme, profile_key)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="sermao",
            theme=f"Sermão: {theme}",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="sermoes",
        )
        return

    if cmd == "personagem":
        char_name = clean_args or memory.pick_character()
        memory.mark_character_studied(char_name)
        sys_p, usr_p = prompts.build_character_prompt(char_name, profile_key)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="personagem",
            theme=f"Personagem: {char_name}",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="personagens",
        )
        return

    if cmd == "conhecer":
        char_name = clean_args or memory.pick_character()
        day = memory.next_journey_day("conhecer", char_name)
        memory.mark_character_studied(char_name)
        sys_p, usr_p = prompts.build_conhecer_prompt(char_name, day, profile_key)
        next_j = ("conhecer", char_name, day + 1) if day < 7 else None
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="conhecer",
            theme=f"Conhecer {char_name} (Dia {day}/7)",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="personagens",
            next_journey=next_j,
        )
        return

    if cmd == "jornada":
        # Remove "7 dias" do final se o usuário digitar "/jornada prosperidade 7 dias"
        subject = re.sub(r"\b7\s*dias\b", "", clean_args, flags=re.IGNORECASE).strip()
        subject = subject or memory.pick_theme(profile_key)
        day = memory.next_journey_day("jornada", subject)
        sys_p, usr_p = prompts.build_journey_prompt(subject, day, profile_key)
        next_j = ("jornada", subject, day + 1) if day < 7 else None
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="jornada",
            theme=f"Jornada {subject} (Dia {day}/7)",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            next_journey=next_j,
        )
        return

    if cmd == "pergunta":
        if not clean_args:
            api.send_message(
                chat_id,
                "Escreva sua pergunta junto com o comando.\nExemplo: `/pergunta Por que Jesus parava pra orar se Ele era Jesus?`",
                message_thread_id=thread_id,
                parse_mode="Markdown",
            )
            return
        sys_p, usr_p = prompts.build_question_prompt(clean_args, profile_key)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="pergunta",
            theme=clean_args[:80],
            target_chat_id=chat_id,
            target_thread_id=thread_id,
        )
        return

    if cmd in ("perguntaoculta", "mepergunta"):
        used = memory.data.get("hidden_questions_used", [])
        sys_p, usr_p = prompts.build_hidden_question_prompt(used, profile_key)
        entry = generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="perguntaoculta",
            theme="Pergunta Oculta",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="perguntas_ocultas",
        )
        first_line = next((ln.strip() for ln in entry["text"].splitlines() if ln.strip()), "")
        if first_line:
            memory.mark_hidden_question(first_line[:140])
        return

    if cmd == "detalhe":
        sys_p, usr_p = prompts.build_detail_prompt(profile_key)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="detalhe",
            theme="Detalhe Pequeno da Bíblia",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="detalhes",
        )
        return

    if cmd == "meconfronta":
        sys_p, usr_p = prompts.build_confront_prompt(profile_key)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="meconfronta",
            theme="Confronto Sábio",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="mentalidade",
        )
        return

    if cmd == "conexao":
        sys_p, usr_p = prompts.build_connection_prompt(clean_args, profile_key)
        theme = f"Conexão: {clean_args}" if clean_args else "Conexão de 3 Versículos"
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="conexao",
            theme=theme[:80],
            target_chat_id=chat_id,
            target_thread_id=thread_id,
        )
        return

    if cmd == "espelho":
        sys_p, usr_p = prompts.build_mirror_prompt(profile_key)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="espelho",
            theme="Espelho (Puxão de Orelha com Amor)",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="mentalidade",
        )
        return

    if cmd == "bomdia":
        theme = clean_args or memory.pick_theme(profile_key)
        sys_p, usr_p = prompts.build_good_morning_prompt(profile_key, theme)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="bomdia",
            theme=f"Bom Dia — {theme}",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="bomdia_boanoite",
        )
        return

    if cmd == "boanoite":
        theme = clean_args or "Gratidão e Paz"
        sys_p, usr_p = prompts.build_good_night_prompt(profile_key, theme)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="boanoite",
            theme=f"Boa Noite — {theme}",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
            force_topic_key="bomdia_boanoite",
        )
        return

    if cmd == "desafio":
        sys_p, usr_p = prompts.build_challenge_prompt(profile_key)
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="desafio",
            theme="Desafio de 2 Minutos",
            target_chat_id=chat_id,
            target_thread_id=thread_id,
        )
        return


def _handle_criarplaylist(
    api: TelegramAPI, chat_id: int, chat_type: str, thread_id: int | None
) -> None:
    """Cria automaticamente os 18 tópicos (pastas da playlist) no grupo com Tópicos."""
    if chat_type not in ("supergroup",):
        api.send_message(
            chat_id,
            "⚠️ Para criar a playlist com pastas:\n"
            "1. Crie um *Grupo* no Telegram\n"
            "2. Nas configurações do grupo, ative *Tópicos*\n"
            "3. Adicione este bot como *Administrador* (com permissão de gerenciar tópicos)\n"
            "4. Envie `/criarplaylist` dentro do grupo!",
            message_thread_id=thread_id,
            parse_mode="Markdown",
        )
        return

    cfg = load_bot_config()
    cfg["group_id"] = chat_id
    topics: dict = cfg.setdefault("topics", {})
    created_now: list[str] = []
    skipped: int = 0

    for key, title in TOPICS_SPEC:
        if key in topics and topics[key]:
            skipped += 1
            continue
        res = api.create_forum_topic(chat_id, title)
        topics[key] = res["message_thread_id"]
        created_now.append(title)

    save_bot_config(cfg)

    try:
        api.set_my_commands(BOT_COMMANDS_MENU)
    except TelegramAPIError as exc:
        logger.warning("Não foi possível atualizar menu de comandos: %s", exc)

    summary = (
        f"✅ *Playlist Bíblica configurada com sucesso!*\n\n"
        f"📁 Pastas criadas agora: *{len(created_now)}*\n"
        f"📁 Pastas já existentes mantidas: *{skipped}*\n\n"
        "• Os horários automáticos (7h, 14h, 21h50, 21h55) vão para *📖 Versículo do Dia* e já arquivam no tema certo.\n"
        "• Para pesquisar sem bagunçar, use o tópico *🔎 Pesquisar*.\n"
        "• Para a mensagem profunda das *23h00 só pro Jeff*, mande `/privado` no chat privado do bot."
    )
    api.send_message(chat_id, summary, message_thread_id=thread_id, parse_mode="Markdown")


def _handle_callback(api: TelegramAPI, memory: BotMemory, callback: dict) -> None:
    """Trata os cliques nos botões: 🎧 Gerar Áudio | 🔁 Outro Tema | 📁 Ver Playlist | #001."""
    cb_id = callback["id"]
    data = callback.get("data", "")
    msg = callback.get("message", {})
    chat_id = int(msg["chat"]["id"])
    thread_id = msg.get("message_thread_id")

    if data.startswith("cfg:"):
        _handle_config_callback(api, cb_id, chat_id, thread_id, data)
        return

    if data.startswith("audio:"):
        entry_id = int(data.split(":")[1])
        entry = memory.get_entry(entry_id)
        if not entry:
            api.answer_callback_query(cb_id, "Mensagem não encontrada na memória.")
            return
        api.answer_callback_query(cb_id, "🎧 Gerando áudio com voz calma...")
        send_audio_for_entry(api=api, entry=entry, chat_id=chat_id, thread_id=thread_id)
        return

    if data.startswith("fav:"):
        entry_id = int(data.split(":")[1])
        entry = memory.get_entry(entry_id)
        if not entry:
            api.answer_callback_query(cb_id, "Mensagem não encontrada.")
            return
        is_new = memory.add_favorite(entry_id)
        if is_new:
            archive_favorite_to_group(api, entry)
            api.answer_callback_query(cb_id, f"⭐ #{entry_id:03d} salvo em Favoritos!")
        else:
            api.answer_callback_query(cb_id, f"⭐ #{entry_id:03d} já está nos Favoritos!")
        return

    if data.startswith("jnext:"):
        parts = data.split(":", 2)
        if len(parts) == 3:
            kind, subject = parts[1], parts[2]
            day = memory.next_journey_day(kind, subject)
            api.answer_callback_query(cb_id, f"⏭️ Abrindo Dia {day}/7 de {subject}...")
            next_j = (kind, subject, day + 1) if day < 7 else None
            if kind == "conhecer":
                sys_p, usr_p = prompts.build_conhecer_prompt(subject, day, "jeff")
                force_t = "personagens"
                theme_label = f"Conhecer {subject} (Dia {day}/7)"
            else:
                sys_p, usr_p = prompts.build_journey_prompt(subject, day, "jeff")
                force_t = None
                theme_label = f"Jornada {subject} (Dia {day}/7)"
            generate_and_deliver(
                api=api,
                memory=memory,
                system_prompt=sys_p,
                user_prompt=usr_p,
                profile_key="jeff",
                mode=kind,
                theme=theme_label,
                target_chat_id=chat_id,
                target_thread_id=thread_id,
                force_topic_key=force_t,
                next_journey=next_j,
            )
            return

    if data.startswith("next:"):
        profile_key = data.split(":")[1]
        api.answer_callback_query(cb_id, "🔁 Sorteando outro tema inédito...")
        theme = memory.pick_theme(profile_key)
        sys_p, usr_p = prompts.build_roulette_prompt(
            profile_key=profile_key,
            theme=theme,
            include_rare_challenge=should_include_rare_challenge(),
        )
        generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=profile_key,
            mode="roleta",
            theme=theme,
            target_chat_id=chat_id,
            target_thread_id=thread_id,
        )
        return

    if data.startswith("playlist:"):
        topic_key = data.split(":")[1]
        api.answer_callback_query(cb_id, "📁 Abrindo playlist...")
        entries = memory.query_playlist(topic_key, limit=10)
        label = TOPICS_BY_KEY.get(topic_key, topic_key)
        text, kb = format_playlist_response(entries, label)
        api.send_message(
            chat_id, text, message_thread_id=thread_id, reply_markup=kb, parse_mode="Markdown"
        )
        return

    if data.startswith("view:"):
        entry_id = int(data.split(":")[1])
        entry = memory.get_entry(entry_id)
        if not entry:
            api.answer_callback_query(cb_id, "Item não encontrado.")
            return
        api.answer_callback_query(cb_id, f"Abrindo #{entry_id:03d}...")
        buttons = make_action_buttons(entry["id"], entry["profile"], entry["topic_key"])
        api.send_message(
            chat_id=chat_id,
            text=format_entry_message(entry),
            message_thread_id=thread_id,
            reply_markup=buttons,
        )
        return

    api.answer_callback_query(cb_id)


_SCHEDULE_PACKS: list[tuple[str, str]] = [
    ("maira", "👩 Maíra (07h05 / 14h05)"),
    ("marialuisa", "👧 Maria Luísa (07h10 / 14h10)"),
    ("jeff", "👨 Jeff (07h00 / 14h00)"),
    ("noite_mae", "🌙 Boa noite Mãe & Filha (21h50)"),
    ("noite_casal", "❤️ Boa noite Casal (21h55)"),
]


def _build_group_config_ui(chat_id: int, thread_id: int | None) -> tuple[str, dict]:
    cfg = load_bot_config()
    schedules = cfg.setdefault("group_schedules", {})
    key = str(chat_id)
    gcfg = schedules.get(key) or {
        "enabled": True,
        "thread_id": thread_id,
        "packs": [p for p, _ in _SCHEDULE_PACKS],
    }
    packs = set(gcfg.get("packs") or [])
    enabled = bool(gcfg.get("enabled", True))
    clean_chat = bool(cfg.get("clean_chat", True))
    is_main = cfg.get("group_id") == chat_id

    rows = []
    for pid, label in _SCHEDULE_PACKS:
        mark = "✅" if pid in packs else "⬜"
        rows.append([{"text": f"{mark} {label}", "callback_data": f"cfg:pack:{pid}"}])
    rows.append([
        {
            "text": "⏸️ Pausar automáticos aqui" if enabled else "▶️ Ativar automáticos aqui",
            "callback_data": "cfg:onoff",
        }
    ])
    if is_main:
        rows.append([
            {
                "text": (
                    "🧹 Modo: Chat Limpo (Maíra, Maria, Jeff + agrupado)"
                    if clean_chat
                    else "📁 Modo: Todos os 19 tópicos"
                ),
                "callback_data": "cfg:clean",
            }
        ])

    txt = (
        "⚙️ *Configuração deste grupo — Bot Bíblico JP*\n\n"
        f"• Envios automáticos aqui: *{'Ativos' if enabled else 'Pausados'}*\n"
        + (
            f"• Organização: *{'Chat Limpo (Maíra, Maria Luísa, Jeff + demais agrupados)' if clean_chat else 'Todos os 19 tópicos'}*\n"
            if is_main
            else ""
        )
        + "\nToque nos botões abaixo para escolher o que roda periodicamente neste grupo:"
    )
    return txt, {"inline_keyboard": rows}


def _send_group_config_menu(api: TelegramAPI, chat_id: int, thread_id: int | None) -> None:
    txt, kb = _build_group_config_ui(chat_id, thread_id)
    api.send_message(chat_id, txt, message_thread_id=thread_id, reply_markup=kb, parse_mode="Markdown")


def _handle_config_callback(
    api: TelegramAPI, cb_id: str, chat_id: int, thread_id: int | None, data: str
) -> None:
    cfg = load_bot_config()
    schedules = cfg.setdefault("group_schedules", {})
    key = str(chat_id)
    gcfg = schedules.setdefault(
        key,
        {
            "enabled": True,
            "thread_id": thread_id,
            "packs": [p for p, _ in _SCHEDULE_PACKS],
        },
    )
    if thread_id is not None:
        gcfg["thread_id"] = thread_id

    if data == "cfg:onoff":
        gcfg["enabled"] = not bool(gcfg.get("enabled", True))
        msg_toast = "▶️ Automáticos ativados!" if gcfg["enabled"] else "⏸️ Automáticos pausados!"
    elif data == "cfg:clean":
        cfg["clean_chat"] = not bool(cfg.get("clean_chat", True))
        msg_toast = "🧹 Chat Limpo ativado!" if cfg["clean_chat"] else "📁 Todos os tópicos ativados!"
    elif data.startswith("cfg:pack:"):
        pid = data.split(":", 2)[2]
        packs = list(gcfg.get("packs") or [])
        if pid in packs:
            packs.remove(pid)
            msg_toast = f"⬜ Removido: {pid}"
        else:
            packs.append(pid)
            msg_toast = f"✅ Ativado: {pid}"
        gcfg["packs"] = packs
    else:
        api.answer_callback_query(cb_id)
        return

    save_bot_config(cfg)
    api.answer_callback_query(cb_id, msg_toast)
    _send_group_config_menu(api, chat_id, thread_id)
