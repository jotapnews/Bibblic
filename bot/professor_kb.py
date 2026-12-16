"""Motor bíblico local baseado no acervo do Professor Bíblico (28 temas, 45 personagens, 150 diários, 302 histórias).

Funciona 100% sem chave de IA (usa bolls.life ARA sem chave para trazer o texto exato do versículo quando online,
e cai para texto curado local se até a internet falhar).
"""

from __future__ import annotations

import json
import logging
import random
import re
import unicodedata
from pathlib import Path
from typing import Any

import requests

from bot.config import DATA_DIR

logger = logging.getLogger(__name__)

PROFESSOR_KB_FILE = DATA_DIR / "professor_biblico.json"
_KB_CACHE: dict[str, Any] | None = None

# Mapeamento código USFM -> (id bolls.life 1..66, nome em português)
_USFM_TO_PT: dict[str, tuple[int, str]] = {
    "GEN": (1, "Gênesis"), "EXO": (2, "Êxodo"), "LEV": (3, "Levítico"), "NUM": (4, "Números"),
    "DEU": (5, "Deuteronômio"), "JOS": (6, "Josué"), "JDG": (7, "Juízes"), "RUT": (8, "Rute"),
    "1SA": (9, "1 Samuel"), "2SA": (10, "2 Samuel"), "1KI": (11, "1 Reis"), "2KI": (12, "2 Reis"),
    "1CH": (13, "1 Crônicas"), "2CH": (14, "2 Crônicas"), "EZR": (15, "Esdras"), "NEH": (16, "Neemias"),
    "EST": (17, "Ester"), "JOB": (18, "Jó"), "PSA": (19, "Salmos"), "PRO": (20, "Provérbios"),
    "ECC": (21, "Eclesiastes"), "SNG": (22, "Cantares"), "ISA": (23, "Isaías"), "JER": (24, "Jeremias"),
    "LAM": (25, "Lamentações"), "EZK": (26, "Ezequiel"), "DAN": (27, "Daniel"), "HOS": (28, "Oséias"),
    "JOL": (29, "Joel"), "AMO": (30, "Amós"), "OBA": (31, "Obadias"), "JON": (32, "Jonas"),
    "MIC": (33, "Miquéias"), "NAM": (34, "Naum"), "HAB": (35, "Habacuque"), "ZEP": (36, "Sofonias"),
    "HAG": (37, "Ageu"), "ZEC": (38, "Zacarias"), "MAL": (39, "Malaquias"), "MAT": (40, "Mateus"),
    "MRK": (41, "Marcos"), "LUK": (42, "Lucas"), "JHN": (43, "João"), "ACT": (44, "Atos"),
    "ROM": (45, "Romanos"), "1CO": (46, "1 Coríntios"), "2CO": (47, "2 Coríntios"), "GAL": (48, "Gálatas"),
    "EPH": (49, "Efésios"), "PHP": (50, "Filipenses"), "COL": (51, "Colossenses"),
    "1TH": (52, "1 Tessalonicenses"), "2TH": (53, "2 Tessalonicenses"), "1TI": (54, "1 Timóteo"),
    "2TI": (55, "2 Timóteo"), "TIT": (56, "Tito"), "PHM": (57, "Filemom"), "HEB": (58, "Hebreus"),
    "JAS": (59, "Tiago"), "1PE": (60, "1 Pedro"), "2PE": (61, "2 Pedro"), "1JN": (62, "1 João"),
    "2JN": (63, "2 João"), "3JN": (64, "3 João"), "JUD": (65, "Judas"), "REV": (66, "Apocalipse"),
}


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def load_professor_kb() -> dict[str, Any]:
    global _KB_CACHE
    if _KB_CACHE is not None:
        return _KB_CACHE
    if not PROFESSOR_KB_FILE.exists():
        _KB_CACHE = {}
        return _KB_CACHE
    try:
        _KB_CACHE = json.loads(PROFESSOR_KB_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Não foi possível carregar %s: %s", PROFESSOR_KB_FILE, exc)
        _KB_CACHE = {}
    return _KB_CACHE


def _fetch_usfm_ref(ref: str, try_live: bool = True) -> str:
    """Converte 'PHP 4:6-7' em 'Filipenses 4:6 - <texto ARA>' via bolls.life (sem chave)."""
    m = re.match(r"^\s*([1-3]?[A-Z]{2,3})\s+(\d+):(\d+)", (ref or "").strip().upper())
    if not m:
        return ref
    code, cap, vers = m.group(1), int(m.group(2)), int(m.group(3))
    info = _USFM_TO_PT.get(code)
    if not info:
        return ref
    book_id, nome_pt = info
    label = f"{nome_pt} {cap}:{vers}"
    if not try_live:
        return label
    try:
        resp = requests.get(f"https://bolls.life/get-verse/ARA/{book_id}/{cap}/{vers}/", timeout=12)
        if resp.status_code == 200:
            txt = re.sub(r"<[^>]+>", "", str((resp.json() or {}).get("text", ""))).strip()
            if txt:
                return f"{label} - {txt}"
    except Exception as exc:
        logger.debug("Falha ao buscar %s no bolls.life: %s", ref, exc)
    return label


def build_from_professor_kb(system_prompt: str, user_prompt: str, try_live: bool = True) -> str | None:
    """Gera devocional/estudo completo usando o acervo do Professor Bíblico (sem nenhuma chave de IA)."""
    kb = load_professor_kb()
    if not kb:
        return None

    low = _norm(f"{system_prompt}\n{user_prompt}")
    m_tema = re.search(r"tema(?:\s+do\s+dia|\s+escolhido)?\s*[:\-]\s*([^\n]{3,70})", user_prompt, re.I)
    tema_pedido = m_tema.group(1).strip(" .\"'") if m_tema else ""
    busca = _norm(tema_pedido or user_prompt)

    is_child = "maria luisa" in low or "infantil" in low
    is_maira = "maira" in low and not is_child

    # 1. Verifica se bate com algum dos 45 personagens bíblicos
    for key, val in (kb.get("personagens") or {}).items():
        if not isinstance(val, list) or len(val) < 2:
            continue
        nome_p, bio = val[0], val[1]
        refs = val[2] if len(val) > 2 and isinstance(val[2], list) else []
        if re.search(rf"\b{re.escape(_norm(key))}\b", busca) or re.search(rf"\b{re.escape(_norm(nome_p))}\b", busca):
            vers = _fetch_usfm_ref(refs[0], try_live=try_live) if refs else "Hebreus 12:1"
            return (
                f"📚 *Prof. Bíblico*\n\n"
                f"1. 📌 Tema do dia\nPersonagem Bíblico: {nome_p}\n\n"
                f"2. 📖 Versículo principal\n{vers}\n\n"
                f"3. 💡 Quem foi {nome_p}\n{bio}\n\n"
                f"4. ✅ Aplicação para hoje\nObserve o que a história de {nome_p} ensina sobre fé, escolhas e obediência a Deus no seu dia de hoje.\n\n"
                f"8. 🙏 Oração curta\nSenhor, obrigado pelos exemplos da Tua Palavra. Ajuda-me a aprender com a história de {nome_p} e caminhar em fidelidade hoje. Amém."
            )

    # 2. Para Maria Luísa (infantil) ou pedido de história: usa uma das 302 histórias bíblicas
    historias = kb.get("historias") or []
    if is_child and historias:
        h = random.choice(historias)
        if isinstance(h, list) and len(h) >= 4:
            titulo_h, livro_c, cap_h, v_ini = h[0], h[1], h[2], h[3]
            vers = _fetch_usfm_ref(f"{livro_c} {cap_h}:{v_ini}", try_live=try_live)
            return (
                f"📚 *Prof. Bíblico*\n\n"
                f"1. 📌 Tema do dia\n{tema_pedido or titulo_h}\n\n"
                f"2. 📖 Versículo principal\n{vers}\n\n"
                f"3. 💡 Historinha da Bíblia\nHoje vamos lembrar da história '{titulo_h}'! "
                "A Bíblia mostra como Deus cuida das pessoas com muito amor, coragem e carinho em todos os momentos. "
                "Mesmo nas situações difíceis, quem confia em Jesus nunca está sozinho.\n\n"
                f"4. ✅ Aplicação para hoje\nConverse com a mamãe e o papai sobre '{titulo_h}' e faça um gesto de bondade hoje!\n\n"
                f"8. 🙏 Oração curta\nPapai do Céu, obrigado pelas histórias lindas da Bíblia. Guarda o meu coração e a minha família hoje. Amém."
            )

    # 3. Verifica se bate com algum dos 28 temas do Professor Bíblico
    for t_key, t_val in (kb.get("temas") or {}).items():
        if not isinstance(t_val, dict):
            continue
        pals = t_val.get("p") or []
        if t_key in busca or any(_norm(p) in busca for p in pals):
            refs = t_val.get("r") or []
            vers = _fetch_usfm_ref(random.choice(refs), try_live=try_live) if refs else "Salmos 23:1"
            dica = t_val.get("d") or t_val.get("c") or (
                f"A Palavra de Deus traz direção prática e segura sobre {tema_pedido or t_key}. "
                "Medite neste versículo com calma e coloque cada decisão diante do Senhor."
            )
            desafios = kb.get("desafios") or []
            acao = random.choice(desafios) if desafios else "Separe 5 minutos hoje para ler este versículo e orar pela sua família."
            oracao = (
                "Senhor, derrama Tua paz e sabedoria sobre o meu lar e renova minhas forças hoje. Amém."
                if is_maira
                else "Senhor, dá-me clareza, firmeza e sabedoria para viver a Tua Palavra na prática hoje. Amém."
            )
            return (
                f"📚 *Prof. Bíblico*\n\n"
                f"1. 📌 Tema do dia\n{tema_pedido or t_key.capitalize()}\n\n"
                f"2. 📖 Versículo principal\n{vers}\n\n"
                f"3. 💡 Reflexão prática\n{dica}\n\n"
                f"4. ✅ Aplicação para hoje\n{acao}\n\n"
                f"8. 🙏 Oração curta\n{oracao}"
            )

    # 4. Fallback geral usando os 150 versículos diários + 15 desafios do Professor Bíblico
    diarios = kb.get("diarios") or []
    if diarios:
        vers = _fetch_usfm_ref(random.choice(diarios), try_live=try_live)
        desafios = kb.get("desafios") or []
        acao = random.choice(desafios) if desafios else "Compartilhe este versículo com alguém da sua família hoje."
        oracao = (
            "Senhor, guarda a minha casa e enche o nosso dia com a Tua presença e paz. Amém."
            if is_maira
            else "Pai, guia meus passos, minhas decisões e o cuidado com a minha família neste dia. Amém."
        )
        return (
            f"📚 *Prof. Bíblico*\n\n"
            f"1. 📌 Tema do dia\n{tema_pedido or 'Palavra do Dia'}\n\n"
            f"2. 📖 Versículo principal\n{vers}\n\n"
            f"3. 💡 Reflexão prática\nA Palavra de Deus é lâmpada para os nossos pés. Quando começamos o dia alinhados com o Senhor, "
            "ganhamos direção, equilíbrio e paz para cada escolha.\n\n"
            f"4. ✅ Aplicação para hoje\n{acao}\n\n"
            f"8. 🙏 Oração curta\n{oracao}"
        )

    return None
