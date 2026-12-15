"""Testes locais para validar perfis, memória, tópicos, prompts, divisão de texto e agendador."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bot import config, prompts
from bot.handlers import _parse_command
from bot.memory import BotMemory, extract_prayer, extract_verse
from bot.profiles import PROFILES, get_profile
from bot.scheduler import DAILY_SLOTS
from bot.service import make_action_buttons
from bot.telegram_api import split_text_for_telegram
from bot.topics import TOPICS_SPEC, build_hashtags, resolve_archive_topic_key


class TestBotBiblicoJP(unittest.TestCase):
    def test_profiles_and_no_duplicate_themes(self) -> None:
        for key in ("jeff", "maira", "marialuisa"):
            p = get_profile(key)
            themes = p["themes"]
            self.assertEqual(len(themes), len(set(themes)), f"Tema duplicado em {key}")
            self.assertTrue(p["voice"].startswith("pt-BR-"))

    def test_19_topics_unique(self) -> None:
        self.assertEqual(len(TOPICS_SPEC), 19)
        keys = [k for k, _ in TOPICS_SPEC]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("favoritos", keys)

    def test_9_daily_slots_exact(self) -> None:
        times = [(s.hour, s.minute, s.slot_id) for s in DAILY_SLOTS]
        self.assertEqual(
            times,
            [
                (7, 0, "0700_jeff"),
                (7, 5, "0705_maira"),
                (7, 10, "0710_marialuisa"),
                (14, 0, "1400_jeff"),
                (14, 5, "1405_maira"),
                (14, 10, "1410_marialuisa"),
                (21, 50, "2150_maira_marialuisa"),
                (21, 55, "2155_jeff_maira"),
                (23, 0, "2300_jeff_privado"),
            ],
        )

    def test_topic_routing_and_hashtags(self) -> None:
        self.assertEqual(resolve_archive_topic_key("sermao", "Fé", "jeff"), "sermoes")
        self.assertEqual(resolve_archive_topic_key("personagem", "Davi", "jeff"), "personagens")
        self.assertEqual(resolve_archive_topic_key("perguntaoculta", "X", "jeff"), "perguntas_ocultas")
        self.assertEqual(resolve_archive_topic_key("detalhe", "X", "jeff"), "detalhes")
        self.assertEqual(resolve_archive_topic_key("roleta", "Prosperidade nas Finanças", "jeff"), "prosperidade")
        tags = build_hashtags("jeff", "Visão Próspera", "roleta", "prosperidade")
        self.assertIn("#prosperidade", tags)
        self.assertIn("#jeff", tags)

    def test_memory_7day_dedup_and_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mem_file = Path(tmp) / "memory.json"
            with patch.object(config, "MEMORY_FILE", mem_file), patch(
                "bot.memory.MEMORY_FILE", mem_file
            ), patch("bot.memory.DATA_DIR", Path(tmp)):
                mem = BotMemory()
                sample_text = (
                    "1. 📌 Tema do dia\nDisciplina\n\n"
                    "2. 📖 Versículo principal\nProvérbios 12:1 - Quem ama a disciplina ama o conhecimento.\n\n"
                    "8. 🙏 Oração curta\nSenhor, dá-me disciplina e constância hoje. Amém."
                )
                entry = mem.add_entry(
                    profile="jeff",
                    mode="roleta",
                    theme="Disciplina",
                    topic_key="mentalidade",
                    hashtags="#mentalidade #jeff",
                    text=sample_text,
                )
                self.assertEqual(entry["id"], 1)
                self.assertIn("Provérbios", entry["verse"])
                self.assertIn("Senhor", entry["prayer"])

                # Disciplina não pode ser sorteada novamente nos próximos 7 dias
                for _ in range(15):
                    picked = mem.pick_theme("jeff")
                    self.assertNotEqual(picked, "Disciplina")

                report = mem.build_history_report()
                self.assertIn("Jeff", report)
                self.assertIn("Disciplina", report)
                self.assertTrue(mem.add_favorite(1))
                self.assertFalse(mem.add_favorite(1))
                self.assertEqual(len(mem.get_favorite_entries()), 1)
                mem.save()
                saved = json.loads(mem_file.read_text(encoding="utf-8"))
                self.assertEqual(saved["counter"], 1)

    def test_buttons_with_next_journey_and_weekly_prompt(self) -> None:
        kb = make_action_buttons(1, "jeff", "personagens", next_journey=("conhecer", "José", 2))
        self.assertEqual(len(kb["inline_keyboard"]), 3)
        self.assertIn("Próximo Dia", kb["inline_keyboard"][0][0]["text"])
        sys_p, usr_p = prompts.build_weekly_summary_prompt([])
        self.assertIn("RESUMO SEMANAL", usr_p)

    def test_command_parser(self) -> None:
        self.assertEqual(_parse_command("/sermao@BotBiblicoJP prosperidade"), ("sermao", "prosperidade"))
        self.assertEqual(_parse_command("/jeff"), ("jeff", ""))
        self.assertEqual(_parse_command("texto normal"), ("", ""))

    def test_prompts_and_text_splitter(self) -> None:
        sys_p, usr_p = prompts.build_roulette_prompt("marialuisa", "Coragem")
        self.assertIn("infantil", sys_p.lower())
        self.assertIn("Coragem", usr_p)

        long_text = "\n\n".join(["Parágrafo de teste " * 40 for _ in range(12)])
        chunks = split_text_for_telegram(long_text, max_len=1000)
        self.assertGreater(len(chunks), 2)
        for c in chunks:
            self.assertLessEqual(len(c), 1000)

    def test_extractors(self) -> None:
        sample = "2. 📖 Versículo principal\nSalmos 23:1 - O Senhor é o meu pastor.\n\n8. 🙏 Oração curta\nObrigado Deus. Amém."
        self.assertEqual(extract_verse(sample), "Salmos 23:1 - O Senhor é o meu pastor.")
        self.assertIn("Obrigado Deus", extract_prayer(sample))

    def test_ai_client_3_layer_fallback(self) -> None:
        from bot import ai_client

        # Simula falha em todas as chaves externas -> deve cair na Camada 3 (contingência bíblica interna)
        with patch.object(ai_client, "GEMINI_API_KEY", ""), patch.object(
            ai_client, "GROQ_API_KEY", ""
        ), patch.object(ai_client, "OPENROUTER_API_KEY", ""), patch.object(
            ai_client, "OPENAI_API_KEY", ""
        ):
            txt = ai_client.generate_text("Perfil infantil Maria Luísa", "Tema: Coragem")
            self.assertIn("1. 📌 Tema do dia", txt)
            self.assertIn("8. 🙏 Oração curta", txt)
            self.assertTrue(extract_verse(txt))
            self.assertTrue(extract_prayer(txt))

        # Priorização de modelos: estáveis antes de preview/exp
        ordered = sorted(
            ["gemini-omni-flash-preview", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemma-3-27b-it"],
            key=ai_client._model_priority,
        )
        self.assertEqual(ordered[0], "gemini-2.5-flash-lite")
        self.assertEqual(ordered[1], "gemini-2.5-flash")
        self.assertEqual(ordered[-1], "gemini-omni-flash-preview")


if __name__ == "__main__":
    unittest.main()
