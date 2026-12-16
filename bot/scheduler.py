"""Agendador automático dos 9 horários fixos (Horário de Brasília - America/Sao_Paulo)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from bot import prompts
from bot.config import load_bot_config, now_brt
from bot.memory import BotMemory
from bot.profiles import get_profile
from bot.service import (
    generate_and_deliver,
    send_audio_for_entry,
    should_include_rare_challenge,
)
from bot.telegram_api import TelegramAPI

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScheduleSlot:
    slot_id: str
    hour: int
    minute: int
    profile_key: str
    kind: str  # morning | afternoon | night_mom_daughter | night_couple | night_jeff_private
    description: str


DAILY_SLOTS: list[ScheduleSlot] = [
    # MANHÃ - 7h00 em diante
    ScheduleSlot("0700_jeff", 7, 0, "jeff", "morning", "Bom dia + versículo do dia na roleta"),
    ScheduleSlot("0705_maira", 7, 5, "maira", "morning", "Bom dia + versículo do dia na roleta"),
    ScheduleSlot("0710_marialuisa", 7, 10, "marialuisa", "morning", "Bom dia + historinha infantil"),
    # TARDE - 14h00 em diante
    ScheduleSlot("1400_jeff", 14, 0, "jeff", "afternoon", "Mentalidade / Prosperidade / Sabedoria"),
    ScheduleSlot("1405_maira", 14, 5, "maira", "afternoon", "Paz / Força / Autoestima"),
    ScheduleSlot("1410_marialuisa", 14, 10, "marialuisa", "afternoon", "Educação / Amizade / Bondade"),
    # NOITE - 21h50, 21h55 e 23h00
    ScheduleSlot("2150_maira_marialuisa", 21, 50, "maira_marialuisa", "night_mom_daughter", "Boa noite mãe e filha com historinha de dormir"),
    ScheduleSlot("2155_jeff_maira", 21, 55, "jeff_maira", "night_couple", "Mensagem de casal / família e paz no lar"),
    ScheduleSlot("2300_jeff_privado", 23, 0, "jeff", "night_jeff_private", "Reflexão profunda noturna só no privado do Jeff"),
]

# Janela de tolerância (em minutos) caso o GitHub Actions atrase o cron
GRACE_WINDOW_MINUTES = 120


def _run_slot(api: TelegramAPI, memory: BotMemory, slot: ScheduleSlot) -> bool:
    """Executa um slot agendado. Retorna True se enviado."""
    cfg = load_bot_config()
    group_id = cfg.get("group_id")
    topics = cfg.get("topics", {})
    jeff_private_id = cfg.get("jeff_private_chat_id")
    profile = get_profile(slot.profile_key)

    if slot.kind == "night_jeff_private":
        if not jeff_private_id:
            logger.warning(
                "Slot %s pulado: jeff_private_chat_id não configurado (mande /privado no chat privado do bot).",
                slot.slot_id,
            )
            return False
        theme = memory.pick_theme("jeff", pool=profile.get("night_deep_themes"))
        sys_p, usr_p = prompts.build_roulette_prompt(
            profile_key="jeff",
            theme=theme,
            include_rare_challenge=False,
            slot_context=(
                "23h00 — Hora silenciosa do Jeff, só no privado dele. "
                "Mensagem mais profunda de evolução mental, evolução da alma, visão próspera e reflexão do dia."
            ),
        )
        entry = generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key="jeff",
            mode="roleta",
            theme=f"Reflexão 23h — {theme}",
            target_chat_id=jeff_private_id,
            target_thread_id=None,
            archive_to_group=False,  # Regra travada: 23h NÃO vai pro grupo, só privado!
        )
        # Áudio automático na hora de dormir (23h00 só no privado do Jeff)
        try:
            send_audio_for_entry(
                api=api,
                entry=entry,
                chat_id=jeff_private_id,
                thread_id=None,
                archive_to_group=False,
            )
        except Exception:
            logger.exception("Falha ao enviar áudio automático das 23h00")
        return True

    # Demais horários vão pro Grupo: no Modo Chat Limpo, Maíra/Maria Luísa/Jeff vão nos 3 tópicos principais e demais agrupados
    if not group_id and not cfg.get("group_schedules"):
        logger.warning(
            "Slot %s pulado: group_id não configurado (mande /criarplaylist ou /config no grupo).",
            slot.slot_id,
        )
        return False

    clean_chat = cfg.get("clean_chat", True)
    if clean_chat and slot.profile_key in ("maira", "marialuisa", "jeff"):
        target_thread_id = topics.get(slot.profile_key) or topics.get("versiculo_dia")
    else:
        target_thread_id = topics.get("versiculo_dia")

    if slot.kind == "morning":
        theme = memory.pick_theme(slot.profile_key)
        sys_p, usr_p = prompts.build_good_morning_prompt(slot.profile_key, theme)
        mode = "roleta"
        force_topic = None
    elif slot.kind == "afternoon":
        theme = memory.pick_theme(slot.profile_key, pool=profile.get("afternoon_themes"))
        sys_p, usr_p = prompts.build_roulette_prompt(
            profile_key=slot.profile_key,
            theme=theme,
            include_rare_challenge=should_include_rare_challenge(),
            slot_context=f"Tarde ({slot.hour:02d}h{slot.minute:02d}) — {slot.description}",
        )
        mode = "roleta"
        force_topic = None
    elif slot.kind == "night_mom_daughter":
        theme = memory.pick_theme("maira_marialuisa")
        sys_p, usr_p = prompts.build_good_night_prompt("maira_marialuisa", theme)
        mode = "boanoite"
        force_topic = "bomdia_boanoite"
    elif slot.kind == "night_couple":
        theme = memory.pick_theme("jeff_maira")
        sys_p, usr_p = prompts.build_good_night_prompt("jeff_maira", theme)
        mode = "boanoite"
        force_topic = "amor"
    else:
        return False

    slot_pack = {
        "maira": "maira",
        "marialuisa": "marialuisa",
        "jeff": "jeff",
        "maira_marialuisa": "noite_mae",
        "jeff_maira": "noite_casal",
    }.get(slot.profile_key, "jeff")

    # Verifica se o grupo principal tem filtro personalizado em group_schedules
    main_cfg = (cfg.get("group_schedules") or {}).get(str(group_id)) if group_id else None
    send_to_main = bool(group_id) and (
        not main_cfg or (main_cfg.get("enabled", True) and slot_pack in (main_cfg.get("packs") or []))
    )

    entry = None
    if send_to_main:
        entry = generate_and_deliver(
            api=api,
            memory=memory,
            system_prompt=sys_p,
            user_prompt=usr_p,
            profile_key=slot.profile_key,
            mode=mode,
            theme=theme,
            target_chat_id=group_id,
            target_thread_id=target_thread_id,
            archive_to_group=not clean_chat,
            force_topic_key=force_topic,
        )
        # Áudio automático na historinha de dormir das 21h50 (Maíra + Maria Luísa)
        if slot.kind == "night_mom_daughter":
            try:
                send_audio_for_entry(
                    api=api,
                    entry=entry,
                    chat_id=group_id,
                    thread_id=target_thread_id,
                    archive_to_group=not clean_chat,
                )
            except Exception:
                logger.exception("Falha ao enviar áudio automático das 21h50")

    # Entrega nos grupos extras que selecionaram este pacote em /config
    from bot.service import format_entry_message, make_action_buttons
    extra_sent = False
    for cid_str, gcfg in (cfg.get("group_schedules") or {}).items():
        if group_id and str(group_id) == str(cid_str):
            continue
        if not gcfg.get("enabled", True) or slot_pack not in (gcfg.get("packs") or []):
            continue
        try:
            extra_cid = int(cid_str)
            extra_tid = gcfg.get("thread_id")
            if entry is None:
                entry = generate_and_deliver(
                    api=api,
                    memory=memory,
                    system_prompt=sys_p,
                    user_prompt=usr_p,
                    profile_key=slot.profile_key,
                    mode=mode,
                    theme=theme,
                    target_chat_id=extra_cid,
                    target_thread_id=extra_tid,
                    archive_to_group=False,
                    force_topic_key=force_topic,
                )
            else:
                api.send_message(
                    chat_id=extra_cid,
                    text=format_entry_message(entry),
                    message_thread_id=extra_tid,
                    reply_markup=make_action_buttons(entry["id"], slot.profile_key, entry["topic_key"]),
                )
            extra_sent = True
        except Exception:
            logger.exception("Falha ao enviar slot %s para grupo extra %s", slot.slot_id, cid_str)

    return bool(send_to_main or extra_sent)


def _run_active_journeys_auto(api: TelegramAPI, memory: BotMemory) -> int:
    """Avança automaticamente 1 dia das jornadas ativas (/jornada ou /conhecer) às 07h15."""
    cfg = load_bot_config()
    group_id = cfg.get("group_id")
    if not group_id:
        return 0
    versiculo_thread_id = cfg.get("topics", {}).get("versiculo_dia")
    pending = memory.get_pending_auto_journeys()
    sent = 0
    for j in pending:
        kind = j.get("kind", "jornada")
        subject = j.get("subject", "")
        if not subject:
            continue
        day = memory.next_journey_day(kind, subject)
        next_j = (kind, subject, day + 1) if day < 7 else None
        if kind == "conhecer":
            sys_p, usr_p = prompts.build_conhecer_prompt(subject, day, "jeff")
            force_t = "personagens"
            theme_label = f"Conhecer {subject} (Dia {day}/7)"
        else:
            sys_p, usr_p = prompts.build_journey_prompt(subject, day, "jeff")
            force_t = None
            theme_label = f"Jornada {subject} (Dia {day}/7)"
        try:
            generate_and_deliver(
                api=api,
                memory=memory,
                system_prompt=sys_p,
                user_prompt=usr_p,
                profile_key="jeff",
                mode=kind,
                theme=theme_label,
                target_chat_id=group_id,
                target_thread_id=versiculo_thread_id,
                archive_to_group=True,
                force_topic_key=force_t,
                next_journey=next_j,
            )
            sent += 1
        except Exception:
            logger.exception("Falha ao avançar jornada automática %s:%s", kind, subject)
    return sent


def _run_weekly_summary(api: TelegramAPI, memory: BotMemory) -> bool:
    """Resumo Semanal da Família JP — todo domingo às 19h00."""
    cfg = load_bot_config()
    group_id = cfg.get("group_id")
    if not group_id:
        return False
    versiculo_thread_id = cfg.get("topics", {}).get("versiculo_dia")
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
        target_chat_id=group_id,
        target_thread_id=versiculo_thread_id,
        archive_to_group=False,
        force_topic_key="versiculo_dia",
    )
    return True


def run_due_schedules(api: TelegramAPI, memory: BotMemory, force_slot_id: str = "") -> int:
    """Verifica e dispara todos os horários devidos agora (ou um slot forçado para teste)."""
    sent_count = 0

    if force_slot_id:
        if force_slot_id == "sunday_1900_resumo":
            if _run_weekly_summary(api, memory):
                memory.mark_slot_sent_today("sunday_1900_resumo")
                return 1
            return 0
        for slot in DAILY_SLOTS:
            if slot.slot_id == force_slot_id:
                logger.info("Disparando slot manual: %s", slot.slot_id)
                if _run_slot(api, memory, slot):
                    memory.mark_slot_sent_today(slot.slot_id)
                    sent_count += 1
                return sent_count
        logger.warning("Slot manual não encontrado: %s", force_slot_id)
        return 0

    now = now_brt()
    now_minutes = now.hour * 60 + now.minute

    for slot in DAILY_SLOTS:
        if memory.is_slot_sent_today(slot.slot_id):
            continue
        slot_minutes = slot.hour * 60 + slot.minute
        if slot_minutes <= now_minutes <= slot_minutes + GRACE_WINDOW_MINUTES:
            logger.info(
                "Executando agendamento %s (%02d:%02d BRT)",
                slot.slot_id,
                slot.hour,
                slot.minute,
            )
            try:
                if _run_slot(api, memory, slot):
                    memory.mark_slot_sent_today(slot.slot_id)
                    sent_count += 1
            except Exception:
                logger.exception("Falha ao executar agendamento %s", slot.slot_id)

    # 07h15 BRT: avança automaticamente jornadas ativas (se houver alguma aberta de dias anteriores)
    if (
        not memory.is_slot_sent_today("0715_jornada_auto")
        and (7 * 60 + 15) <= now_minutes <= (7 * 60 + 15 + GRACE_WINDOW_MINUTES)
    ):
        auto_sent = _run_active_journeys_auto(api, memory)
        if auto_sent:
            memory.mark_slot_sent_today("0715_jornada_auto")
            sent_count += auto_sent

    # Domingo 19h00 BRT: Resumo Semanal da Família JP
    if (
        now.weekday() == 6
        and not memory.is_slot_sent_today("sunday_1900_resumo")
        and (19 * 60) <= now_minutes <= (19 * 60 + GRACE_WINDOW_MINUTES)
    ):
        try:
            if _run_weekly_summary(api, memory):
                memory.mark_slot_sent_today("sunday_1900_resumo")
                sent_count += 1
        except Exception:
            logger.exception("Falha ao enviar resumo semanal de domingo")

    return sent_count
