"""Ponto de entrada do Bot Bíblico JP (executado pelo GitHub Actions a cada 5 minutos)."""

from __future__ import annotations

import argparse
import logging
import sys

from bot.handlers import handle_update
from bot.memory import BotMemory
from bot.scheduler import run_due_schedules
from bot.telegram_api import TelegramAPI

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("bot_biblico_jp")


def poll_updates(api: TelegramAPI, memory: BotMemory) -> int:
    """Busca e processa todas as mensagens/cliques pendentes no Telegram."""
    offset = memory.last_update_id + 1 if memory.last_update_id else 0
    updates = api.get_updates(offset=offset, limit=50)
    processed = 0

    for update in updates:
        update_id = int(update["update_id"])
        # Atualiza offset antes para evitar loop infinito caso uma mensagem dê erro
        memory.last_update_id = update_id
        memory.save()
        handle_update(api, memory, update)
        memory.save()
        processed += 1

    return processed


def main() -> int:
    parser = argparse.ArgumentParser(description="Bot Bíblico JP")
    parser.add_argument(
        "--force-slot",
        default="",
        help="Força o disparo imediato de um horário agendado (ex: 0700_jeff, 2300_jeff_privado)",
    )
    parser.add_argument(
        "--skip-poll",
        action="store_true",
        help="Pula leitura de comandos e roda apenas agendamentos",
    )
    args = parser.parse_args()

    api = TelegramAPI()
    memory = BotMemory()

    if not args.skip_poll:
        count = poll_updates(api, memory)
        logger.info("Updates processados: %d", count)

    sent = run_due_schedules(api, memory, force_slot_id=args.force_slot.strip())
    if sent:
        logger.info("Agendamentos enviados: %d", sent)

    memory.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
