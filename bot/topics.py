"""Definição dos 18 tópicos (pastas da playlist) no grupo com Tópicos do Telegram."""

from __future__ import annotations

import re
import unicodedata

# Lista ordenada exatamente como definida na Playlist do Telegram
TOPICS_SPEC: list[tuple[str, str]] = [
    # TÓPICOS FIXOS - AUTOMÁTICO
    ("versiculo_dia", "📖 Versículo do Dia"),
    ("oracoes", "🙏 Orações"),
    ("audios", "🎧 Áudios"),
    ("favoritos", "⭐ Favoritos"),
    # TÓPICOS POR TEMA - PESQUISA
    ("prosperidade", "💰 Prosperidade e Finanças"),
    ("mentalidade", "🧠 Mentalidade e Evolução Mental"),
    ("alma", "✨ Evolução da Alma e Espiritual"),
    ("amor", "❤️ Amor, Carinho, Respeito, Bondade"),
    ("fe", "🕊️ Fé, Humildade, Sabedoria"),
    ("educacao", "📚 Educação e Crescimento"),
    ("jeff", "👨 Jeff - Homem"),
    ("maira", "👩 Maíra - Mulher"),
    ("marialuisa", "👧 Maria Luísa - Criança"),
    ("personagens", "👑 Personagens - Quem Seguiu Jesus"),
    ("perguntas_ocultas", "❓ Perguntas que Ninguém Faz"),
    ("detalhes", "🔍 Detalhes Pequenos da Bíblia"),
    ("sermoes", "🎤 Sermões"),
    ("bomdia_boanoite", "🌙 Boa Noite / Bom Dia"),
    # TÓPICO ESPECIAL
    ("pesquisar", "🔎 Pesquisar"),
]

TOPICS_BY_KEY: dict[str, str] = dict(TOPICS_SPEC)


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def resolve_archive_topic_key(mode: str, theme: str, profile_key: str) -> str:
    """Escolhe UM único tópico ideal da playlist para arquivar sem redundância."""
    mode = (mode or "").lower()
    t = _normalize(theme)

    # Modos com pasta dedicada
    if mode == "sermao":
        return "sermoes"
    if mode in ("personagem", "conhecer"):
        return "personagens"
    if mode == "perguntaoculta":
        return "perguntas_ocultas"
    if mode == "detalhe":
        return "detalhes"
    if mode in ("bomdia", "boanoite"):
        return "bomdia_boanoite"

    # Roteamento por palavras-chave do tema
    if any(k in t for k in ("prosper", "financ", "dinheiro", "mesada", "provisao", "trabalho")):
        return "prosperidade"
    if any(k in t for k in ("mental", "disciplin", "constanc", "coragem", "confront", "espelho", "decidir", "foco")):
        return "mentalidade"
    if any(k in t for k in ("alma", "espirit", "crista", "padroes", "oracao", "orar")):
        return "alma"
    if any(k in t for k in ("amor", "carinho", "respeito", "bondade", "esposa", "casal", "lar", "perda", "amigo", "dividir", "acolh", "matern", "familia")):
        return "amor"
    if any(k in t for k in ("fe", "humild", "sabedoria", "gratid", "agradec", "paz", "ansiedad", "autoestima", "forca", "medo", "paciencia")):
        return "fe"
    if any(k in t for k in ("educa", "crescimento", "emocional", "obedienc", "ajudar", "animais", "mentir", "ciume", "raiva", "exemplo")):
        return "educacao"
    if any(k in t for k in ("personag", "davi", "rute", "jose", "ester", "paulo", "jesus")):
        return "personagens"

    # Fallback para a pasta do perfil
    if profile_key in ("jeff", "maira", "marialuisa"):
        return profile_key
    return "fe"


def build_hashtags(profile_key: str, theme: str, mode: str, topic_key: str) -> str:
    """Gera hashtags curtas e limpas para busca rápida no Telegram."""
    tags: list[str] = []

    def add_tag(raw: str) -> None:
        clean = re.sub(r"[^a-z0-9]", "", _normalize(raw))
        if clean and f"#{clean}" not in tags:
            tags.append(f"#{clean}")

    add_tag(topic_key.replace("_", ""))
    add_tag(profile_key.replace("_", ""))
    if mode and mode not in ("roleta",):
        add_tag(mode)
    # Pega primeira palavra relevante do tema
    for word in _normalize(theme).split():
        if len(word) >= 4 and word not in ("como", "para", "sobre", "hoje", "eram", "quem"):
            add_tag(word)
            break

    return " ".join(tags[:4])
