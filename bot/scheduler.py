"""Agendador automático dos 9 horários fixos (Horário de Brasília - America/Sao_Paulo)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from bot import prompts
from bot.config import load_bot_config, now_brt
from bot.memory import BotMemory
from bot.profiles import get_profile
from bot.service import generate_and_deliver, should_include_rare_challenge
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
GRACE_WINDOW_MINUTES = 55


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
        generate_and_deliver(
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
        return True

    # Demais horários vão pro Grupo (tópico 📖 Versículo do Dia) e arquivam no tema certo
    if not group_id:
        logger.warning(
            "Slot %s pulado: group_id não configurado (mande /criarplaylist no grupo).",
            slot.slot_id,
        )
        return False

    versiculo_thread_id = topics.get("versiculo_dia")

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

    generate_and_deliver(
        api=api,
        memory=memory,
        system_prompt=sys_p,
        user_prompt=usr_p,
        profile_key=slot.profile_key,
        mode=mode,
        theme=theme,
        target_chat_id=group_id,
        target_thread_id=versiculo_thread_id,
        archive_to_group=True,
        force_topic_key=force_topic,
    )
    return True


def run_due_schedules(api: TelegramAPI, memory: BotMemory, force_slot_id: str = "") -> int:
    """Verifica e dispara todos os horários devidos agora (ou um slot forçado para teste)."""
    sent_count = 0

    if force_slot_id:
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

    return sent_count
