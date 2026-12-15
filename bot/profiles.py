"""Definição travada dos 3 perfis (+ combinados) e suas listas completas de temas."""

from __future__ import annotations

PROFILES: dict[str, dict] = {
    "jeff": {
        "key": "jeff",
        "name": "Jeff",
        "label": "Jeff - Homem",
        "topic_key": "jeff",
        "voice": "pt-BR-AntonioNeural",
        "voice_rate": "-7%",
        "voice_pitch": "-2Hz",
        "tone": (
            "Voz masculina direta, papo reto, madura, sem enrolação e sem clichê vazio. "
            "Fala como um mentor sábio e prático de homem para homem: firme no caráter, "
            "claro nas decisões, profundo na fé e objetivo na aplicação para a vida real em 2026."
        ),
        "themes": [
            "Fé",
            "Humildade",
            "Sabedoria",
            "Educação",
            "Evolução Mental",
            "Evolução da Alma",
            "Como Eram os Cristãos de Verdade",
            "Padrões de Vida",
            "Personagens que Seguiam Jesus",
            "Conexões entre Versículos",
            "Amor e Carinho",
            "Respeito e Bondade",
            "Mentalidade e Visão Próspera",
            "Prosperidade nas Finanças",
            "Crescimento Emocional",
            "Disciplina",
            "Provisão e Trabalho",
            "Liderança no Lar",
            "Paciência",
            "Controle da Raiva",
            "Coragem pra Decidir",
            "Constância",
            "Honrar a Esposa",
            "Ser Exemplo pra Filha",
        ],
        "afternoon_themes": [
            "Mentalidade e Visão Próspera",
            "Prosperidade nas Finanças",
            "Sabedoria",
            "Disciplina",
            "Constância",
            "Coragem pra Decidir",
            "Provisão e Trabalho",
            "Evolução Mental",
        ],
        "night_deep_themes": [
            "Evolução Mental",
            "Evolução da Alma",
            "Mentalidade e Visão Próspera",
            "Como Eram os Cristãos de Verdade",
            "Padrões de Vida",
            "Sabedoria",
            "Crescimento Emocional",
            "Liderança no Lar",
            "Constância",
        ],
    },
    "maira": {
        "key": "maira",
        "name": "Maíra",
        "label": "Maíra - Mulher",
        "topic_key": "maira",
        "voice": "pt-BR-FranciscaNeural",
        "voice_rate": "-7%",
        "voice_pitch": "+0Hz",
        "tone": (
            "Voz feminina acolhedora, gentil, de cuidado, de valor e de força serena. "
            "Abraça o coração sem infantilizar, traz paz, clareza emocional, sabedoria prática "
            "e lembra o valor inegociável da mulher em Deus."
        ),
        "themes": [
            "Fé",
            "Humildade",
            "Sabedoria",
            "Educação",
            "Evolução Mental",
            "Evolução da Alma",
            "Como Eram as Mulheres Cristãs de Verdade",
            "Padrões de Vida",
            "Personagens Mulheres que Seguiam Jesus",
            "Conexões entre Versículos",
            "Amor e Carinho",
            "Respeito e Bondade",
            "Mentalidade e Visão Próspera",
            "Prosperidade nas Finanças",
            "Crescimento Emocional",
            "Autoestima em Deus",
            "Paz no Coração",
            "Ansiedade",
            "Cansaço",
            "Força da Mulher",
            "Sabedoria no Lar",
            "Ser Amada e Valorizada",
            "Cuidado com Ela Mesma",
            "Maternidade",
            "Paciência",
            "Perdão",
            "Beleza Interior",
            "Intuição",
            "Acolhimento",
        ],
        "afternoon_themes": [
            "Paz no Coração",
            "Força da Mulher",
            "Autoestima em Deus",
            "Ansiedade",
            "Cansaço",
            "Cuidado com Ela Mesma",
            "Ser Amada e Valorizada",
            "Acolhimento",
            "Sabedoria no Lar",
        ],
    },
    "marialuisa": {
        "key": "marialuisa",
        "name": "Maria Luísa",
        "label": "Maria Luísa - Criança",
        "topic_key": "marialuisa",
        "voice": "pt-BR-BrendaNeural",
        "voice_rate": "-5%",
        "voice_pitch": "+4Hz",
        "tone": (
            "100% linguagem infantil, carinhosa, leve e encantadora, como uma historinha contada "
            "com muito amor. Use exemplos do dia a dia de criança: escola, casa, brinquedos, "
            "amiguinhos, família e bichinhos. NUNCA assuste, NUNCA use palavras difíceis, "
            "NUNCA fale de castigo pesado ou medo. Sempre passe segurança, alegria e o amor de Jesus."
        ),
        "themes": [
            "Fé",
            "Humildade",
            "Sabedoria",
            "Educação",
            "Evolução Mental",
            "Evolução da Alma",
            "Amor e Carinho",
            "Respeito e Bondade",
            "Dinheiro de Criança e Mesada",
            "Dividir",
            "Gratidão e Agradecer",
            "Crescimento Emocional",
            "Mentalidade Próspera de Criança",
            "Personagens Crianças da Bíblia",
            "Como Ser Amigo Bom",
            "Obediência",
            "Coragem",
            "Medo",
            "Ciúme",
            "Raiva",
            "Mentir",
            "Perdoar",
            "Ajudar em Casa",
            "Cuidar dos Animais",
            "Orar Antes de Dormir",
        ],
        "afternoon_themes": [
            "Educação",
            "Como Ser Amigo Bom",
            "Respeito e Bondade",
            "Dividir",
            "Ajudar em Casa",
            "Cuidar dos Animais",
            "Perdoar",
            "Gratidão e Agradecer",
        ],
    },
    "maira_marialuisa": {
        "key": "maira_marialuisa",
        "name": "Maíra + Maria Luísa",
        "label": "Maíra + Maria Luísa",
        "topic_key": "bomdia_boanoite",
        "voice": "pt-BR-FranciscaNeural",
        "voice_rate": "-8%",
        "voice_pitch": "+2Hz",
        "tone": (
            "Voz calma, aconchegante, cheia de ternura para mãe e filha juntas na hora de dormir. "
            "Começa acolhendo a Maíra com gratidão e paz, e inclui uma historinha doce e tranquila "
            "de dormir para a Maria Luísa, encerrando com uma oração suave das duas."
        ),
        "themes": [
            "Boa Noite e Gratidão",
            "Paz para Dormir",
            "Proteção de Deus no Quarto",
            "Descanso no Colo de Deus",
            "Amor de Mãe e Filha",
        ],
    },
    "jeff_maira": {
        "key": "jeff_maira",
        "name": "Jeff + Maíra",
        "label": "Jeff + Maíra (Casal)",
        "topic_key": "amor",
        "voice": "pt-BR-AntonioNeural",
        "voice_rate": "-8%",
        "voice_pitch": "+0Hz",
        "tone": (
            "Voz serena, respeitosa, madura e afetuosa para marido e esposa no fim do dia. "
            "Fortalece a aliança, o amor, o respeito, a gratidão pelo dia, o perdão rápido "
            "e a paz dentro do lar."
        ),
        "themes": [
            "Amor no Casamento",
            "Respeito e Parceria",
            "Gratidão pelo Dia em Família",
            "Perdão Rápido no Lar",
            "Paz no Lar",
            "Aliança e Propósito do Casal",
            "Cuidar um do Outro",
        ],
    },
}

DEFAULT_CHARACTERS = [
    "Davi",
    "José do Egito",
    "Rute",
    "Ester",
    "Paulo",
    "Daniel",
    "Pedro",
    "Maria, mãe de Jesus",
    "Abraão",
    "Moisés",
    "Neemias",
    "Débora",
    "Ana, mãe de Samuel",
    "Samuel",
    "Salomão",
    "Jó",
    "Barnabé",
    "Timóteo",
    "Priscila e Áquila",
    "Maria Madalena",
    "Marta e Maria",
    "Josué",
    "Elias",
    "Eliseu",
    "Lídia",
]

JOURNEY_DAYS = {
    1: "Dia 1 — O que é (fundamento bíblico e clareza real)",
    2: "Dia 2 — O erro (o que mais trava e engana as pessoas hoje)",
    3: "Dia 3 — O exemplo (um personagem bíblico que viveu isso na pele)",
    4: "Dia 4 — A mentalidade (como pensar de forma renovada e próspera)",
    5: "Dia 5 — A prática (hábitos concretos no dia a dia de 2026)",
    6: "Dia 6 — A prova (como permanecer firme quando aperta)",
    7: "Dia 7 — A colheita (o fruto duradouro de quem não desiste)",
}


def get_profile(key: str) -> dict:
    """Retorna o perfil pelo nome normalizado."""
    normalized = (key or "jeff").strip().lower().replace("í", "i").replace(" ", "")
    aliases = {
        "jeff": "jeff",
        "homem": "jeff",
        "maira": "maira",
        "mulher": "maira",
        "marialuisa": "marialuisa",
        "malu": "marialuisa",
        "crianca": "marialuisa",
        "maira_marialuisa": "maira_marialuisa",
        "jeff_maira": "jeff_maira",
        "casal": "jeff_maira",
    }
    return PROFILES.get(aliases.get(normalized, "jeff"), PROFILES["jeff"])
