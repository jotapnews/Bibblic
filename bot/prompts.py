"""Prompts estruturados no Formato Longo Definitivo (3 a 5 minutos de áudio)."""

from __future__ import annotations

from bot.profiles import JOURNEY_DAYS, get_profile

LONG_FORMAT_RULES = """
REGRAS OBRIGATÓRIAS DE FORMATO (TEXTO LONGO PARA ÁUDIO DE 3 A 5 MINUTOS):
- Escreva em português do Brasil natural, fluido e gostoso de ouvir em voz alta (como se alguém estivesse conversando de perto).
- Tamanho alvo: entre 550 e 750 palavras (aproximadamente 3 a 5 minutos de leitura calma em áudio).
- NÃO use tabelas, NÃO use links, NÃO use marcação técnica pesada. Use apenas parágrafos bem respirados e títulos claros com emoji discreto.
- Siga EXATAMENTE estas 8 seções, nesta ordem:

1. 📌 Tema do dia
(Título claro e forte)

2. 📖 Versículo principal
(Livro, capítulo e versículo completos, em tradução clara em português)

3. 🏛️ O que estava acontecendo naquela época
(Quem escreveu, para quem, por que escreveu, qual era o cenário real e o que aquele povo estava vivendo)

4. 🌍 Analogia pros dias de hoje
(O que isso significa em 2026 — no trabalho, em casa, no dinheiro, na mente e nas decisões diárias)

5. ⚖️ O que as pessoas não fazem hoje, mas deveriam fazer
(Contraste direto Antigamente x Hoje: o que os cristãos ou sábios bíblicos faziam com constância e que hoje quase ninguém faz, mas muda completamente o jogo)

6. 🛠️ O que fazer na prática
(2 ou 3 atitudes simples, claras e aplicáveis ainda hoje — SEM transformar em desafio cronometrado)

7. 🔗 Conexão (SÓ SE AJUDAR)
(Só inclua esta seção se um segundo versículo realmente clarear o entendimento. Se não precisar, OMITA totalmente a seção 7.)

8. 🙏 Oração curta
(Sempre no final: uma oração sincera, curta e direta de 3 a 5 linhas, pronta pra pessoa orar junto.)
"""

CHILD_LONG_FORMAT_RULES = """
REGRAS OBRIGATÓRIAS PARA A MARIA LUÍSA (100% LINGUAGEM INFANTIL, 3 A 4 MINUTOS DE ÁUDIO):
- Fale com doçura, alegria e simplicidade, como quem conta uma historinha linda pra uma criança.
- NUNCA use palavras difíceis, NUNCA assuste, NUNCA fale de castigo ou medo.
- Tamanho alvo: entre 450 e 600 palavras (3 a 4 minutos de áudio calmo).
- Use exemplos de escola, casa, brinquedos, amiguinhos, família e bichinhos.
- Siga esta estrutura carinhosa adaptada pra criança:

1. 🌟 Assunto de hoje
2. 📖 Versículo da Bíblia (curtinho e fácil de entender)
3. 🏰 A historinha lá daquela época (contada de um jeito bem gostoso de imaginar)
4. 🧸 Como isso acontece hoje na escola e em casa (analogia com brinquedos, amigos e família)
5. 💡 O jeitinho bonito que a gente pode lembrar de fazer (contraste suave do que muita gente esquece mas faz o coração feliz)
6. 🌈 2 ou 3 coisinhas legais pra fazer hoje
7. 🙏 Oração curtinha de hoje (sempre no final, bem doce e simples)
"""


def _base_system_prompt(profile_key: str) -> str:
    profile = get_profile(profile_key)
    return (
        f"Você é o mentor bíblico oficial da família JP, escrevendo agora especificamente para: {profile['label']}.\n"
        f"TOM E VOZ OBRIGATÓRIOS: {profile['tone']}\n"
        "Seja fiel às Escrituras, profundo, humano, claro e prático. Evite jargões robóticos ou frases de IA como 'neste texto vamos explorar'. "
        "Comece direto no conteúdo."
    )


def build_roulette_prompt(
    profile_key: str,
    theme: str,
    include_rare_challenge: bool = False,
    slot_context: str = "",
) -> tuple[str, str]:
    """Prompt padrão da roleta automática ou /jeff, /maira, /marialuisa."""
    system = _base_system_prompt(profile_key)
    rules = CHILD_LONG_FORMAT_RULES if profile_key == "marialuisa" else LONG_FORMAT_RULES

    extra_challenge = ""
    if include_rare_challenge:
        extra_challenge = (
            "\nBÔNUS RARO DA ROLETA: Como caiu o bônus raro hoje, adicione antes da Oração curta "
            "uma mini seção '⚡ Desafio rápido de 2 minutos' com 1 ação simples de 2 minutos."
        )

    slot_note = f"\nMOMENTO DO DIA: {slot_context}" if slot_context else ""

    user = (
        f"Prepare a mensagem completa de hoje com o tema: **{theme}**.{slot_note}\n"
        f"{rules}\n"
        f"{extra_challenge}\n"
        "Na primeira linha da sua resposta, NÃO coloque saudação genérica fora da estrutura; "
        "comece direto na seção 1."
    )
    return system, user


def build_sermon_prompt(theme: str, profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /sermao [tema] — 4 a 5 minutos, início, 3 pontos, apelo final."""
    system = _base_system_prompt(profile_key)
    user = (
        f"Escreva um SERMÃO COMPLETO de 4 a 5 minutos de áudio (~700 a 850 palavras) sobre o tema: **{theme}**.\n"
        "Estrutura obrigatória:\n"
        "1. 🎤 Título do Sermão e Versículo-Base (completo)\n"
        "2. 🏛️ Introdução e Contexto da Época (o que acontecia naquela época e por que isso importa hoje em 2026)\n"
        "3. 🔹 Ponto 1 — Fundamento (verdade bíblica com contraste Antigamente x Hoje)\n"
        "4. 🔹 Ponto 2 — Virada de Mentalidade (analogia real no trabalho, casa, finanças e coração)\n"
        "5. 🔹 Ponto 3 — Postura Prática (o que quase ninguém faz hoje mas transforma a vida)\n"
        "6. 🔥 Apelo Final (chamado firme, amoroso e memorável à decisão)\n"
        "7. 🙏 Oração curta (sempre no final)\n"
        "Escreva de forma viva, cadenciada para áudio, sem enrolação."
    )
    return system, user


def build_character_prompt(character: str, profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /personagem [nome]."""
    system = _base_system_prompt(profile_key)
    user = (
        f"Faça um estudo completo e longo (3 a 5 minutos de áudio, ~650 a 800 palavras) sobre o personagem bíblico: **{character}**.\n"
        "Estrutura obrigatória:\n"
        "1. 👑 Personagem e Versículo-chave\n"
        "2. 🏛️ Quem era e o que vivia naquela época (história completa e contexto real)\n"
        "3. 🧭 Padrão de vida e rotina (o que esse personagem fazia todo dia, seus hábitos e escolhas)\n"
        "4. ✅ O que deu certo (virtudes, decisões sábias e fidelidade)\n"
        "5. ⚠️ O que deu errado (erros reais, fraquezas e o que aprendemos com eles)\n"
        "6. 🌍 O que copiar hoje em 2026 (contraste Antigamente x Hoje + 2 ou 3 atitudes práticas)\n"
        "7. 🙏 Oração curta (sempre no final)"
    )
    return system, user


def build_conhecer_prompt(character: str, day: int, profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /conhecer [personagem] — estudo profundo de 7 dias."""
    system = _base_system_prompt(profile_key)
    day_focus = JOURNEY_DAYS.get(day, JOURNEY_DAYS[1])
    user = (
        f"Este é o estudo profundo de 7 dias sobre o personagem bíblico **{character}**.\n"
        f"Hoje estamos no **{day_focus}** (Dia {day} de 7).\n"
        "Aprofunde MUITO mais do que um resumo comum, explorando detalhes históricos, emocionais e espirituais desse personagem.\n"
        f"{LONG_FORMAT_RULES}"
    )
    return system, user


def build_journey_prompt(theme: str, day: int, profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /jornada [tema] — 7 dias aprofundando o mesmo tema."""
    system = _base_system_prompt(profile_key)
    day_focus = JOURNEY_DAYS.get(day, JOURNEY_DAYS[1])
    user = (
        f"Esta é a JORNADA DE 7 DIAS sobre o tema: **{theme}**.\n"
        f"Hoje é o **{day_focus}** (Dia {day} de 7).\n"
        "Mantenha foco total no objetivo específico deste dia da jornada.\n"
        f"{LONG_FORMAT_RULES}"
    )
    return system, user


def build_question_prompt(question: str, profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /pergunta [sua pergunta]."""
    system = _base_system_prompt(profile_key)
    user = (
        f"Responda de forma bíblica, profunda, clara e completa (3 a 5 minutos de áudio) à pergunta:\n"
        f"\"{question}\"\n\n"
        f"{LONG_FORMAT_RULES}"
    )
    return system, user


def build_hidden_question_prompt(
    used_questions: list[str], profile_key: str = "jeff"
) -> tuple[str, str]:
    """Prompt para /perguntaoculta e /mepergunta."""
    system = _base_system_prompt(profile_key)
    avoid = "\n".join(f"- {q}" for q in used_questions[-30:]) if used_questions else "Nenhuma ainda."
    user = (
        "Crie UMA 'Pergunta Oculta' — uma pergunta bíblica e existencial que 99% das pessoas nunca fazem, "
        "mas que quando respondida expande a mente, a fé e a sabedoria.\n"
        f"NÃO repita nenhuma destas perguntas já feitas:\n{avoid}\n\n"
        "Coloque a Pergunta Oculta em destaque logo na seção 1 (📌 Tema do dia) e responda seguindo o formato longo completo:\n"
        f"{LONG_FORMAT_RULES}"
    )
    return system, user


def build_detail_prompt(profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /detalhe — 1 versículo famoso e 1 detalhe pequeno que 99% não vê."""
    system = _base_system_prompt(profile_key)
    user = (
        "Escolha UM versículo bíblico muito famoso e revele UM detalhe pequeno (uma palavra no original, "
        "o contexto imediato, a ordem das palavras ou um detalhe cultural da época) que 99% das pessoas passam batido "
        "e que muda completamente o entendimento.\n"
        f"{LONG_FORMAT_RULES}"
    )
    return system, user


def build_confront_prompt(profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /meconfronta — pergunta direta que obriga a pensar."""
    system = _base_system_prompt(profile_key)
    user = (
        "Modo CONFRONTO SÁBIO: Comece com uma pergunta cirúrgica e honesta que obriga a pessoa a parar tudo e refletir "
        "sobre sua vida, suas escolhas, sua fé ou sua postura em 2026. Depois desenvolva a resposta com verdade e graça no formato longo:\n"
        f"{LONG_FORMAT_RULES}"
    )
    return system, user


def build_connection_prompt(verse_or_topic: str, profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /conexao [versículo] — mostra como 3 versículos se ligam."""
    system = _base_system_prompt(profile_key)
    focus = (
        f"Parta do versículo ou tema: **{verse_or_topic}**"
        if verse_or_topic
        else "Escolha um versículo poderoso da Bíblia"
    )
    user = (
        f"{focus} e mostre como **3 versículos de livros diferentes da Bíblia** se conectam como peças de um quebra-cabeça, "
        "revelando uma verdade maior para a vida em 2026.\n"
        "Cite os 3 versículos completos, explique o contexto de cada um, faça a analogia para hoje, mostre o contraste "
        "Antigamente x Hoje, dê 2 ou 3 passos práticos e finalize com uma 🙏 Oração curta. "
        "Tamanho alvo: 550 a 750 palavras (3 a 5 minutos de áudio)."
    )
    return system, user


def build_mirror_prompt(profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /espelho — modo direto, puxão de orelha com amor."""
    system = _base_system_prompt(profile_key)
    user = (
        "Modo ESPELHO: Puxão de orelha direto, sincero e cheio de amor — sem passar pano para desculpas, "
        "preguiça espiritual, murmuração ou distração, mas sempre levantando a pessoa com dignidade e esperança.\n"
        f"{LONG_FORMAT_RULES}"
    )
    return system, user


def build_good_morning_prompt(
    profile_key: str, theme: str = ""
) -> tuple[str, str]:
    """Prompt para /bomdia e rotina das 07h."""
    system = _base_system_prompt(profile_key)
    rules = CHILD_LONG_FORMAT_RULES if profile_key == "marialuisa" else LONG_FORMAT_RULES
    theme_line = f"Tema do dia sorteado na roleta: **{theme}**." if theme else "Escolha um tema leve e fortalecedor para começar bem o dia."
    user = (
        f"Mensagem de BOM DIA leve, inspiradora e completa para começar o dia com Deus. {theme_line}\n"
        f"{rules}"
    )
    return system, user


def build_good_night_prompt(
    profile_key: str, theme: str = ""
) -> tuple[str, str]:
    """Prompt para /boanoite e rotinas das 21h50 / 21h55."""
    system = _base_system_prompt(profile_key)
    if profile_key == "maira_marialuisa":
        user = (
            f"Mensagem de BOA NOITE das 21h50 para Maíra e Maria Luísa juntas. Tema: **{theme or 'Gratidão e Paz para Dormir'}**.\n"
            "Formato calmo e aconchegante (3 a 4 minutos de áudio, ~550 palavras):\n"
            "1. 🌙 Boa noite de paz (tema do dia)\n"
            "2. 📖 Versículo de descanso e proteção\n"
            "3. 💛 Palavra curta de calma e gratidão para a Maíra desligar a mente\n"
            "4. 🧸 Historinha doce de dormir para a Maria Luísa (100% linguagem infantil, nunca assusta)\n"
            "5. 🙏 Oração curta de boa noite para mãe e filha rezarem juntas antes de dormir"
        )
        return system, user

    if profile_key == "jeff_maira":
        user = (
            f"Mensagem de BOA NOITE das 21h55 para o casal Jeff e Maíra. Tema: **{theme or 'Amor, Respeito e Paz no Lar'}**.\n"
            "Foco em casal/família, amor, respeito, gratidão pelo dia, perdão e paz no lar.\n"
            f"{LONG_FORMAT_RULES}"
        )
        return system, user

    rules = CHILD_LONG_FORMAT_RULES if profile_key == "marialuisa" else LONG_FORMAT_RULES
    user = (
        f"Mensagem de BOA NOITE calma, de gratidão, para desligar a mente e dormir em paz. Tema: **{theme or 'Paz e Gratidão'}**.\n"
        f"{rules}"
    )
    return system, user


def build_challenge_prompt(profile_key: str = "jeff") -> tuple[str, str]:
    """Prompt para /desafio — desafio prático de 2 minutos."""
    system = _base_system_prompt(profile_key)
    user = (
        "Crie um DESAFIO BÍBLICO PRÁTICO DE 2 MINUTOS que a pessoa pode cumprir AGORA mesmo.\n"
        "Inclua:\n"
        "1. ⚡ Nome do Desafio de 2 Minutos\n"
        "2. 📖 Versículo curto que fundamenta\n"
        "3. 🎯 O que fazer exatamente nos próximos 2 minutos (passo a passo simples)\n"
        "4. 🧠 Por que isso muda sua mente e seu coração hoje\n"
        "5. 🙏 Oração relâmpago (2 linhas)"
    )
    return system, user


def build_weekly_summary_prompt(entries: list[dict]) -> tuple[str, str]:
    """Prompt para o Resumo Semanal de Domingo às 19h (e comando /resumo)."""
    system = (
        "Você é o mentor bíblico oficial da família JP (Jeff, Maíra e Maria Luísa). "
        "Escreva um fechamento de domingo à noite caloroso, sábio, inspirador e unido para toda a família."
    )
    if entries:
        bullet_lines = []
        for e in entries[-30:]:
            verse_part = f" — {e['verse']}" if e.get("verse") else ""
            bullet_lines.append(
                f"- {e['date']} | {get_profile(e['profile'])['name']} | {e['theme']}{verse_part}"
            )
        week_log = "\n".join(bullet_lines)
    else:
        week_log = "Primeira semana iniciando agora! Faça um resumo motivador de boas-vindas."

    user = (
        "Faça o RESUMO SEMANAL DA FAMÍLIA JP (3 a 4 minutos de áudio, ~550 a 700 palavras) "
        "com base no que foi estudado nos últimos 7 dias:\n\n"
        f"{week_log}\n\n"
        "Estrutura obrigatória:\n"
        "1. 🗓️ Resumo da Semana da Família JP\n"
        "2. 👨 O que marcou a semana do Jeff (destaques e direção prática)\n"
        "3. 👩 O que marcou a semana da Maíra (paz, força e cuidado)\n"
        "4. 👧 O que marcou a semana da Maria Luísa (em linguagem doce e simples)\n"
        "5. 📖 Versículo-âncora para a nova semana que começa amanhã\n"
        "6. 🎯 1 foco simples de família para a semana\n"
        "7. 🙏 Oração de bênção pela família para a nova semana"
    )
    return system, user
