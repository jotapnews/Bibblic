"""Memória metódica do bot em data/memory.json (sem repetir temas em 7 dias)."""

from __future__ import annotations

import json
import random
import re
import unicodedata
from datetime import timedelta

from bot.config import DATA_DIR, MEMORY_FILE, now_brt
from bot.profiles import DEFAULT_CHARACTERS, get_profile


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()


class BotMemory:
    """Gerencia histórico, numeração #001, deduplicação de 7 dias e jornadas."""

    def __init__(self) -> None:
        self.data = self._load()

    def _load(self) -> dict:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        default = {
            "last_update_id": 0,
            "counter": 0,
            "entries": [],
            "favorites": [],
            "characters_studied": [],
            "hidden_questions_used": [],
            "journeys": {},
            "scheduled_sent": {},
        }
        if MEMORY_FILE.exists():
            try:
                loaded = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
                default.update(loaded)
            except json.JSONDecodeError:
                pass
        return default

    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Mantém scheduled_sent limpo (últimos 14 dias)
        sent = self.data.get("scheduled_sent", {})
        if len(sent) > 14:
            for old_key in sorted(sent.keys())[:-14]:
                sent.pop(old_key, None)

        # Mantém até 300 entradas completas no JSON para o repositório ficar sempre leve e rápido
        if len(self.data.get("entries", [])) > 300:
            self.data["entries"] = self.data["entries"][-300:]

        MEMORY_FILE.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @property
    def last_update_id(self) -> int:
        return int(self.data.get("last_update_id", 0))

    @last_update_id.setter
    def last_update_id(self, value: int) -> None:
        self.data["last_update_id"] = int(value)

    def _recent_themes(self, profile_key: str, days: int = 7) -> set[str]:
        cutoff = (now_brt() - timedelta(days=days)).strftime("%Y-%m-%d")
        yesterday = (now_brt() - timedelta(days=1)).strftime("%Y-%m-%d")
        today = now_brt().strftime("%Y-%m-%d")
        blocked: set[str] = set()
        for entry in self.data.get("entries", []):
            entry_date = entry.get("iso_date", "")
            # Nunca repete o que saiu ontem ou hoje (para ninguém)
            if entry_date in (yesterday, today):
                blocked.add(_normalize(entry.get("theme", "")))
            # Nunca repete para a mesma pessoa nos últimos 7 dias
            if entry.get("profile") == profile_key and entry_date >= cutoff:
                blocked.add(_normalize(entry.get("theme", "")))
        return blocked

    def pick_theme(self, profile_key: str, pool: list[str] | None = None) -> str:
        """Escolhe um tema inédito na roleta respeitando a trava de 7 dias."""
        profile = get_profile(profile_key)
        candidates = list(pool or profile["themes"])
        blocked = self._recent_themes(profile_key, days=7)
        available = [t for t in candidates if _normalize(t) not in blocked]
        if not available:
            # Se já girou todos os temas do pool, libera evitando apenas os últimos 2 dias
            blocked_short = self._recent_themes(profile_key, days=2)
            available = [t for t in candidates if _normalize(t) not in blocked_short] or candidates
        return random.choice(available)

    def pick_character(self) -> str:
        """Escolhe um personagem ainda não estudado."""
        studied = {_normalize(c) for c in self.data.get("characters_studied", [])}
        available = [c for c in DEFAULT_CHARACTERS if _normalize(c) not in studied]
        if not available:
            available = DEFAULT_CHARACTERS
        return random.choice(available)

    def mark_character_studied(self, name: str) -> None:
        norm = _normalize(name)
        existing = {_normalize(c) for c in self.data.get("characters_studied", [])}
        if norm and norm not in existing:
            self.data.setdefault("characters_studied", []).append(name.strip())

    def mark_hidden_question(self, question: str) -> None:
        q = question.strip()
        if q and q not in self.data.get("hidden_questions_used", []):
            self.data.setdefault("hidden_questions_used", []).append(q)

    def next_journey_day(self, kind: str, subject: str) -> int:
        """Controla o dia atual (1..7) de /jornada ou /conhecer."""
        key = f"{kind}:{_normalize(subject)}"
        journeys = self.data.setdefault("journeys", {})
        current = int(journeys.get(key, {}).get("day", 0))
        next_day = 1 if current >= 7 else current + 1
        journeys[key] = {
            "kind": kind,
            "subject": subject.strip(),
            "day": next_day,
            "updated": now_brt().strftime("%Y-%m-%d"),
        }
        return next_day

    def get_pending_auto_journeys(self) -> list[dict]:
        """Retorna jornadas ativas (Dia 1..6) que ainda não avançaram hoje."""
        today = now_brt().strftime("%Y-%m-%d")
        pending = []
        for j in self.data.get("journeys", {}).values():
            if int(j.get("day", 0)) < 7 and j.get("updated", "") < today:
                pending.append(j)
        return pending

    def add_favorite(self, entry_id: int) -> bool:
        """Marca uma mensagem como favorita. Retorna True se era nova."""
        favs = self.data.setdefault("favorites", [])
        if int(entry_id) not in favs:
            favs.append(int(entry_id))
            return True
        return False

    def get_favorite_entries(self, limit: int = 10) -> list[dict]:
        """Retorna as últimas N mensagens favoritadas."""
        fav_ids = list(reversed(self.data.get("favorites", [])))
        result = []
        for fid in fav_ids:
            entry = self.get_entry(fid)
            if entry:
                result.append(entry)
            if len(result) >= limit:
                break
        return result

    def get_entries_last_days(self, days: int = 7) -> list[dict]:
        """Retorna todas as entradas dos últimos N dias para o Resumo Semanal."""
        cutoff = (now_brt() - timedelta(days=days)).strftime("%Y-%m-%d")
        return [e for e in self.data.get("entries", []) if e.get("iso_date", "") >= cutoff]

    def is_slot_sent_today(self, slot_id: str) -> bool:
        today = now_brt().strftime("%Y-%m-%d")
        return slot_id in self.data.get("scheduled_sent", {}).get(today, [])

    def mark_slot_sent_today(self, slot_id: str) -> None:
        today = now_brt().strftime("%Y-%m-%d")
        slots = self.data.setdefault("scheduled_sent", {}).setdefault(today, [])
        if slot_id not in slots:
            slots.append(slot_id)

    def add_entry(
        self,
        *,
        profile: str,
        mode: str,
        theme: str,
        topic_key: str,
        hashtags: str,
        text: str,
    ) -> dict:
        """Registra nova mensagem numerada (#001, #002...) na memória."""
        self.data["counter"] = int(self.data.get("counter", 0)) + 1
        entry_id = self.data["counter"]
        now = now_brt()
        verse = extract_verse(text)
        prayer = extract_prayer(text)

        entry = {
            "id": entry_id,
            "iso_date": now.strftime("%Y-%m-%d"),
            "date": now.strftime("%d/%m"),
            "time": now.strftime("%H:%M"),
            "profile": profile,
            "mode": mode,
            "theme": theme,
            "verse": verse,
            "topic_key": topic_key,
            "hashtags": hashtags,
            "text": text,
            "prayer": prayer,
        }
        self.data.setdefault("entries", []).append(entry)
        return entry

    def get_entry(self, entry_id: int) -> dict | None:
        for entry in reversed(self.data.get("entries", [])):
            if int(entry.get("id", 0)) == int(entry_id):
                return entry
        return None

    def get_last_entry(self, profile: str | None = None) -> dict | None:
        for entry in reversed(self.data.get("entries", [])):
            if profile is None or entry.get("profile") == profile:
                return entry
        return None

    def query_playlist(self, query: str = "", limit: int = 10) -> list[dict]:
        """Retorna os últimos N registros filtrados por tema, perfil, modo ou hashtag."""
        entries = list(reversed(self.data.get("entries", [])))
        q = _normalize(query)
        if not q:
            return entries[:limit]

        filtered = []
        for e in entries:
            haystack = _normalize(
                f"{e.get('profile','')} {e.get('theme','')} {e.get('mode','')} "
                f"{e.get('topic_key','')} {e.get('hashtags','')}"
            )
            if q in haystack:
                filtered.append(e)
            if len(filtered) >= limit:
                break
        return filtered

    def build_history_report(self) -> str:
        """Gera relatório metódico de /historico com contagem, último tema e o que falta."""
        entries = self.data.get("entries", [])
        lines = [
            f"📊 *Histórico Metódico — Total: {self.data.get('counter', 0)} mensagens*\n"
        ]

        for pkey in ("jeff", "maira", "marialuisa"):
            profile = get_profile(pkey)
            p_entries = [e for e in entries if e.get("profile") == pkey]
            count = len(p_entries)
            last_theme = p_entries[-1]["theme"] if p_entries else "Nenhum ainda"
            done_themes = {_normalize(e.get("theme", "")) for e in p_entries}
            remaining = [t for t in profile["themes"] if _normalize(t) not in done_themes]
            rem_preview = ", ".join(remaining[:5]) if remaining else "Todos já foram vistos! 🎉"
            if len(remaining) > 5:
                rem_preview += f" (+{len(remaining) - 5})"

            lines.append(
                f"• *{profile['name']}*: {count} mensagens\n"
                f"  Último tema: _{last_theme}_\n"
                f"  Falta ainda: {rem_preview}\n"
            )

        chars = self.data.get("characters_studied", [])
        lines.append(
            f"👑 *Personagens estudados ({len(chars)}):* "
            + (", ".join(chars[-8:]) if chars else "Nenhum ainda")
        )
        return "\n".join(lines)


def extract_verse(text: str) -> str:
    """Extrai a linha do versículo principal para registrar na memória."""
    match = re.search(r"📖[^\n]*\n+([^\n]{8,180})", text)
    if match:
        return match.group(1).strip().strip("*_")
    return ""


def extract_prayer(text: str) -> str:
    """Extrai a oração curta do final para arquivar no tópico 🙏 Orações."""
    match = re.search(r"(🙏[^\n]*\n[\s\S]+)$", text)
    if match:
        return match.group(1).strip()
    return ""
