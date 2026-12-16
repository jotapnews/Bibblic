"""Cliente de IA resiliente com 3 camadas internas de contingência:
1. Pool inteligente de modelos Gemini estáveis + modelos Gemma (cota separada na mesma chave) + retry com backoff.
2. Provedores alternativos (Groq gratuito, OpenRouter gratuito, OpenAI) com múltiplos modelos.
3. Contingência bíblica interna offline (nunca despeja erro técnico HTTP 429/503 no grupo da família).
"""

from __future__ import annotations

import logging
import random
import re
import time

import requests

from bot.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    OPENROUTER_API_KEY,
    OPENROUTER_MODEL,
)

logger = logging.getLogger(__name__)


class AIClientError(RuntimeError):
    """Erro ao chamar provedor de IA."""


_EXCLUDED_MODEL_TOKENS = (
    "embedding",
    "tts",
    "image",
    "vision",
    "audio",
    "live",
    "omni",
    "robotics",
    "computer-use",
    "aqa",
    "imagen",
    "veo",
    "learnlm",
)


def _model_priority(name: str) -> tuple[int, str]:
    """Ordena modelos descobertos: estáveis flash-lite/flash primeiro, gemma depois, preview/exp por último."""
    low = name.lower()
    is_unstable = any(tok in low for tok in ("preview", "exp", "experimental", "thinking"))
    if not is_unstable and "flash-lite" in low:
        return (0, low)
    if not is_unstable and "flash" in low:
        return (1, low)
    if not is_unstable and "gemma-3" in low:
        return (2, low)
    if not is_unstable and "pro" in low:
        return (3, low)
    if "flash-lite" in low:
        return (4, low)
    if "flash" in low:
        return (5, low)
    return (6, low)


def _discover_gemini_models() -> list[str]:
    """Consulta a API do Gemini para descobrir os modelos disponíveis na conta."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_API_KEY}"
    try:
        resp = requests.get(url, timeout=25)
        if resp.status_code != 200:
            logger.warning("ListModels Gemini HTTP %s: %s", resp.status_code, resp.text[:300])
            return []
        data = resp.json()
        candidates: list[str] = []
        for item in data.get("models", []):
            methods = item.get("supportedGenerationMethods", [])
            if "generateContent" not in methods:
                continue
            name = item.get("name", "")
            if name.startswith("models/"):
                name = name[len("models/") :]
            low = name.lower()
            if not name or any(tok in low for tok in _EXCLUDED_MODEL_TOKENS):
                continue
            if "gemini" in low or "gemma-3" in low:
                candidates.append(name)
        candidates.sort(key=_model_priority)
        if candidates:
            logger.info("Modelos Gemini/Gemma descobertos na conta: %s", ", ".join(candidates[:10]))
        return candidates[:10]
    except Exception as exc:
        logger.warning("Falha ao listar modelos Gemini: %s", exc)
        return []


def _call_gemini(system_prompt: str, user_prompt: str) -> str:
    # Prioriza modelos estáveis de maior cota + Gemma (cota separada na mesma chave Google AI Studio)
    models_to_try: list[str] = []
    for m in (
        GEMINI_MODEL,
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemma-3-27b-it",
        "gemma-3-12b-it",
        "gemini-2.5-pro",
    ):
        if m and m not in models_to_try:
            models_to_try.append(m)

    last_err = ""

    def try_models(candidates: list[str], tried: set[str]) -> str | None:
        nonlocal last_err
        for model in candidates:
            if not model or model in tried:
                continue
            tried.add(model)
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={GEMINI_API_KEY}"
            )
            # Modelos Gemma na API do Gemini não aceitam system_instruction separado
            gen_cfg: dict = {"temperature": 0.8, "maxOutputTokens": 8192}
            if "2.5" in model.lower():
                gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
            if model.lower().startswith("gemma"):
                payload = {
                    "contents": [
                        {
                            "role": "user",
                            "parts": [{"text": f"{system_prompt}\n\n---\n\n{user_prompt}"}],
                        }
                    ],
                    "generationConfig": gen_cfg,
                }
            else:
                payload = {
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": gen_cfg,
                }

            try:
                resp = requests.post(url, json=payload, timeout=40)
            except requests.RequestException as exc:
                last_err = f"Modelo {model} erro de rede/timeout: {exc}"
                logger.warning("%s — tentando próximo modelo...", last_err)
                continue

            if resp.status_code in (400, 404, 429, 500, 502, 503, 504):
                last_err = f"Modelo {model} HTTP {resp.status_code}: {resp.text[:160]}"
                logger.warning("%s — tentando próximo modelo...", last_err)
                continue
            if resp.status_code != 200:
                raise AIClientError(f"Gemini ({model}) HTTP {resp.status_code}: {resp.text[:250]}")
            data = resp.json()
            try:
                parts = data["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts).strip()
                if not text:
                    raise ValueError("Resposta vazia do Gemini")
                logger.info("Gemini/Gemma respondeu com sucesso usando modelo: %s", model)
                return text
            except (KeyError, IndexError, ValueError) as exc:
                last_err = f"Modelo {model} resposta inválida: {exc}"
                logger.warning("%s — tentando próximo modelo...", last_err)
                continue
        return None

    # Rodada 1: lista estável + descoberta dinâmica
    tried_r1: set[str] = set()
    result = try_models(models_to_try, tried_r1)
    if result is not None:
        return result

    discovered = _discover_gemini_models()
    result = try_models(discovered, tried_r1)
    if result is not None:
        return result

    # Rodada 2 (backoff curto): picos momentâneos 503/429 costumam passar em segundos
    time.sleep(3)
    retry_list = [m for m in ("gemini-2.5-flash-lite", "gemini-2.5-flash", "gemma-3-27b-it") if m]
    result = try_models(retry_list, set())
    if result is not None:
        return result

    raise AIClientError(f"Nenhum modelo Gemini/Gemma respondeu: {last_err}")


def _call_openai_compatible(
    base_url: str,
    api_key: str,
    models: list[str],
    system_prompt: str,
    user_prompt: str,
    extra_headers: dict[str, str] | None = None,
) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    last_err = ""
    for model in dict.fromkeys(m for m in models if m):
        payload = {
            "model": model,
            "temperature": 0.8,
            "max_tokens": 2400,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = requests.post(base_url, headers=headers, json=payload, timeout=50)
        except requests.RequestException as exc:
            last_err = f"{model} erro de rede/timeout: {exc}"
            logger.warning("%s — tentando próximo modelo...", last_err)
            continue
        if resp.status_code in (404, 429, 500, 502, 503, 504):
            last_err = f"{model} HTTP {resp.status_code}: {resp.text[:160]}"
            logger.warning("%s — tentando próximo modelo...", last_err)
            continue
        if resp.status_code != 200:
            last_err = f"{model} HTTP {resp.status_code}: {resp.text[:200]}"
            continue
        data = resp.json()
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
        if text:
            logger.info("Provedor alternativo respondeu com sucesso usando: %s", model)
            return text
        last_err = f"{model} resposta vazia"
    raise AIClientError(last_err or "Nenhum modelo respondeu")


# ---------------------------------------------------------------------------
# Camada 3: Contingência bíblica interna offline (quando todas as APIs caem)
# ---------------------------------------------------------------------------
_FALLBACK_DEVOCIONAIS: dict[str, list[dict[str, str]]] = {
    "marialuisa": [
        {
            "tema": "Coragem com Jesus",
            "versiculo": "Josué 1:9 - Seja forte e corajoso! Não tenha medo, pois o Senhor, o seu Deus, estará com você por onde você andar.",
            "explicacao": (
                "Sabe quando a gente sente um friozinho na barriga antes de fazer algo novo ou quando fica escuro? "
                "Deus prometeu para Josué — e promete para você também — que Ele segura a nossa mão o tempo todo. "
                "Com Jesus pertinho, o medo fica pequenininho e o coração fica cheio de paz."
            ),
            "acao": "Hoje, quando sentir receio de algo, respire fundo e diga: 'Jesus está comigo!' e dê um abraço bem forte na mamãe e no papai.",
            "oracao": "Papai do Céu, obrigado por cuidar de mim em todos os momentos. Enche o meu coração de coragem, alegria e amor. Amém.",
        },
        {
            "tema": "Coração Bondoso",
            "versiculo": "Efésios 4:32 - Sejam bondosos e compassivos uns para com os outros.",
            "explicacao": (
                "Ser bondoso é tratar as pessoas, os amiguinhos e até os bichinhos com carinho e respeito. "
                "Quando a gente ajuda em casa, empresta um brinquedo ou fala com jeitinho doce, "
                "a gente espalha o amor de Jesus por onde passa."
            ),
            "acao": "Faça hoje um gesto de carinho sem ninguém pedir: ajude a guardar algo ou elogie alguém da sua família.",
            "oracao": "Senhor Jesus, ensina-me a ter um coração doce, paciente e bondoso com todo mundo hoje. Amém.",
        },
        {
            "tema": "Gratidão a Deus",
            "versiculo": "Salmos 118:1 - Deem graças ao Senhor, porque Ele é bom; o seu amor dura para sempre.",
            "explicacao": (
                "Deus nos dá tantos presentes todos os dias: nossa família, a comida na mesa, o sol, a chuva e a chance de aprender e brincar. "
                "Um coração agradecido é sempre mais feliz porque enxerga o cuidado de Deus nas pequenas coisas."
            ),
            "acao": "Antes de dormir hoje, conte 3 coisas boas que aconteceram no seu dia e agradeça a Deus por cada uma.",
            "oracao": "Obrigado, Deus, pela minha família, pela minha saúde e por cuidar tão bem de mim todos os dias. Amém.",
        },
    ],
    "maira": [
        {
            "tema": "Paz que Guarda o Coração",
            "versiculo": "Filipenses 4:6-7 - Não andem ansiosos por coisa alguma, mas em tudo, pela oração e súplicas, e com ação de graças, apresentem seus pedidos a Deus.",
            "explicacao": (
                "Na rotina corrida de cuidar da casa, do trabalho e da família, a mente facilmente tenta carregar o peso de amanhã hoje. "
                "A Palavra nos convida a trocar a preocupação pela entrega: quando colocamos cada detalhe nas mãos de Deus, "
                "a paz d'Ele guarda nossos pensamentos e renova as forças."
            ),
            "acao": "Tire 5 minutos de silêncio hoje, entregue a Deus aquilo que mais está pesando no seu coração e descanse na certeza do cuidado d'Ele.",
            "oracao": "Senhor, entrego em Tuas mãos a minha casa, minha mente e o meu coração. Derrama Tua paz sobre este dia e renova as minhas forças. Amém.",
        },
        {
            "tema": "Sabedoria que Edifica o Lar",
            "versiculo": "Provérbios 14:1 - A mulher sábia edifica a sua casa.",
            "explicacao": (
                "Edificar um lar não significa perfeição, mas construir diariamente um ambiente de acolhimento, diálogo e fé. "
                "Pequenas palavras de incentivo, paciência nos momentos tensos e constância na oração transformam a atmosfera da família."
            ),
            "acao": "Diga hoje uma palavra específica de encorajamento e carinho para cada pessoa da sua casa.",
            "oracao": "Deus amado, dá-me sabedoria, mansidão e discernimento para edificar meu lar com amor e graça todos os dias. Amém.",
        },
    ],
    "jeff": [
        {
            "tema": "Constância, Sabedoria e Liderança",
            "versiculo": "Provérbios 16:3 - Consagre ao Senhor tudo o que você faz, e os seus planos serão bem-sucedidos.",
            "explicacao": (
                "Grandes resultados nascem de decisões firmes e disciplina diária alinhadas com a vontade de Deus. "
                "Consagrar o trabalho ao Senhor significa agir com integridade, foco no que realmente importa e confiança de que "
                "Ele abre portas onde o esforço humano sozinho não alcança."
            ),
            "acao": "Defina hoje a principal prioridade do seu dia, entregue-a em oração e execute-a com excelência e calma.",
            "oracao": "Senhor, guia minhas decisões, fortalece minha mente e abençoa o trabalho das minhas mãos para honrar a Ti e cuidar da minha família. Amém.",
        },
        {
            "tema": "Força e Firmeza nos Desafios",
            "versiculo": "Isaías 41:10 - Não tema, pois estou com você; não tenha medo, pois sou o seu Deus. Eu o fortalecerei e o ajudarei.",
            "explicacao": (
                "Pressões e imprevistos fazem parte da caminhada de quem constrói e lidera. "
                "A verdadeira firmeza não vem de ter controle sobre tudo, mas de saber quem caminha ao seu lado. "
                "Com Deus como base, cada obstáculo vira degrau de maturidade."
            ),
            "acao": "Diante de qualquer problema hoje, evite reagir no impulso: ore por 30 segundos, organize os fatos e dê o próximo passo certo.",
            "oracao": "Pai, obrigado por ser minha força e direção. Dá-me clareza, coragem e serenidade para vencer cada desafio hoje. Amém.",
        },
    ],
}


# ---------------------------------------------------------------------------
# Camada 3: Busca bíblica ao vivo na internet SEM CHAVE (bolls.life — Bíblia ARA)
# Camada 4: Contingência bíblica interna 100% offline
# ---------------------------------------------------------------------------
_LIVROS_BIBLIA_PT: dict[int, str] = {
    1: "Gênesis", 2: "Êxodo", 3: "Levítico", 4: "Números", 5: "Deuteronômio",
    6: "Josué", 7: "Juízes", 8: "Rute", 9: "1 Samuel", 10: "2 Samuel",
    11: "1 Reis", 12: "2 Reis", 13: "1 Crônicas", 14: "2 Crônicas", 15: "Esdras",
    16: "Neemias", 17: "Ester", 18: "Jó", 19: "Salmos", 20: "Provérbios",
    21: "Eclesiastes", 22: "Cantares", 23: "Isaías", 24: "Jeremias", 25: "Lamentações",
    26: "Ezequiel", 27: "Daniel", 28: "Oséias", 29: "Joel", 30: "Amós",
    31: "Obadias", 32: "Jonas", 33: "Miquéias", 34: "Naum", 35: "Habacuque",
    36: "Sofonias", 37: "Ageu", 38: "Zacarias", 39: "Malaquias", 40: "Mateus",
    41: "Marcos", 42: "Lucas", 43: "João", 44: "Atos", 45: "Romanos",
    46: "1 Coríntios", 47: "2 Coríntios", 48: "Gálatas", 49: "Efésios", 50: "Filipenses",
    51: "Colossenses", 52: "1 Tessalonicenses", 53: "2 Tessalonicenses", 54: "1 Timóteo",
    55: "2 Timóteo", 56: "Tito", 57: "Filemom", 58: "Hebreus", 59: "Tiago",
    60: "1 Pedro", 61: "2 Pedro", 62: "1 João", 63: "2 João", 64: "3 João",
    65: "Judas", 66: "Apocalipse",
}


def _fetch_live_bible_verse(tema: str) -> str | None:
    """Busca um versículo real em português (ARA) na internet sem precisar de chave de API."""
    palavras = [p for p in re.findall(r"[A-Za-zÀ-ú]{4,}", tema or "") if p.lower() not in ("sobre", "para", "como", "tema", "vida", "deus")]
    query = palavras[0] if palavras else ""
    try:
        if query:
            resp = requests.get(
                "https://bolls.life/find/ARA/",
                params={"search": query},
                timeout=15,
            )
            if resp.status_code == 200:
                resultados = resp.json() or []
                bons = [
                    r for r in resultados
                    if isinstance(r, dict) and 35 <= len(str(r.get("text", ""))) <= 260
                ]
                if bons:
                    v = random.choice(bons[:20])
                    livro = _LIVROS_BIBLIA_PT.get(int(v.get("book", 0)), "Bíblia")
                    texto = re.sub(r"<[^>]+>", "", str(v.get("text", ""))).strip()
                    return f"{livro} {v.get('chapter')}:{v.get('verse')} - {texto}"
        resp = requests.get("https://bolls.life/get-random-verse/ARA/", timeout=15)
        if resp.status_code == 200:
            v = resp.json() or {}
            livro = _LIVROS_BIBLIA_PT.get(int(v.get("book", 0)), "Bíblia")
            texto = re.sub(r"<[^>]+>", "", str(v.get("text", ""))).strip()
            if texto:
                return f"{livro} {v.get('chapter')}:{v.get('verse')} - {texto}"
    except Exception as exc:
        logger.warning("Busca bíblica ao vivo (bolls.life) indisponível: %s", exc)
    return None


def _local_biblical_fallback(system_prompt: str, user_prompt: str, try_live: bool = True) -> str:
    """Gera um devocional bíblico real: usa o acervo do Professor Bíblico + bolls.life ARA (sem chave) ou banco offline."""
    try:
        from bot.professor_kb import build_from_professor_kb
        kb_text = build_from_professor_kb(system_prompt, user_prompt, try_live=try_live)
        if kb_text:
            return kb_text
    except Exception as exc:
        logger.warning("Fallback Professor Bíblico indisponível: %s", exc)

    low = f"{system_prompt}\n{user_prompt}".lower()
    if "maria luísa" in low or "maria luisa" in low or "infantil" in low:
        bucket = "marialuisa"
    elif "maíra" in low or "maira" in low:
        bucket = "maira"
    else:
        bucket = "jeff"

    item = random.choice(_FALLBACK_DEVOCIONAIS[bucket])
    m_tema = re.search(r"tema(?:\s+do\s+dia|\s+escolhido)?\s*[:\-]\s*([^\n]{3,70})", user_prompt, re.I)
    tema = m_tema.group(1).strip(" .\"'") if m_tema else item["tema"]

    versiculo = _fetch_live_bible_verse(tema) if try_live else None
    versiculo_final = versiculo or item["versiculo"]

    return (
        f"1. 📌 Tema do dia\n{tema}\n\n"
        f"2. 📖 Versículo principal\n{versiculo_final}\n\n"
        f"3. 💡 Reflexão prática\n{item['explicacao']}\n\n"
        f"4. ✅ Aplicação para hoje\n{item['acao']}\n\n"
        f"8. 🙏 Oração curta\n{item['oracao']}"
    )


def generate_text(system_prompt: str, user_prompt: str) -> str:
    """Gera texto com 3 camadas: Gemini/Gemma -> Provedores alternativos (Groq/OpenRouter/OpenAI) -> Fallback bíblico interno."""
    errors: list[str] = []

    # Camada 1: Google Gemini + Gemma (com retry e descoberta de modelos estáveis)
    if GEMINI_API_KEY:
        try:
            return _call_gemini(system_prompt, user_prompt)
        except Exception as exc:
            logger.warning("Falha na Camada 1 (Gemini/Gemma): %s", exc)
            errors.append(f"Gemini: {exc}")

    # Camada 2A: Groq (gratuito e ultrarrápido, se GROQ_API_KEY estiver nos Secrets)
    if GROQ_API_KEY:
        try:
            return _call_openai_compatible(
                "https://api.groq.com/openai/v1/chat/completions",
                GROQ_API_KEY,
                [GROQ_MODEL, "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
                system_prompt,
                user_prompt,
            )
        except Exception as exc:
            logger.warning("Falha na Camada 2A (Groq): %s", exc)
            errors.append(f"Groq: {exc}")

    # Camada 2B: OpenRouter (modelos :free gratuitos, se OPENROUTER_API_KEY estiver nos Secrets)
    if OPENROUTER_API_KEY:
        try:
            return _call_openai_compatible(
                "https://openrouter.ai/api/v1/chat/completions",
                OPENROUTER_API_KEY,
                [
                    OPENROUTER_MODEL,
                    "meta-llama/llama-3.3-70b-instruct:free",
                    "google/gemma-3-27b-it:free",
                ],
                system_prompt,
                user_prompt,
                extra_headers={"HTTP-Referer": "https://github.com/bot-biblico-jp", "X-Title": "Bot Biblico JP"},
            )
        except Exception as exc:
            logger.warning("Falha na Camada 2B (OpenRouter): %s", exc)
            errors.append(f"OpenRouter: {exc}")

    # Camada 2C: OpenAI (se OPENAI_API_KEY estiver nos Secrets)
    if OPENAI_API_KEY:
        try:
            return _call_openai_compatible(
                "https://api.openai.com/v1/chat/completions",
                OPENAI_API_KEY,
                [OPENAI_MODEL, "gpt-4o-mini"],
                system_prompt,
                user_prompt,
            )
        except Exception as exc:
            logger.warning("Falha na Camada 2C (OpenAI): %s", exc)
            errors.append(f"OpenAI: {exc}")

    # Camada 3: Contingência bíblica interna offline (garante entrega sem despejar erro técnico no grupo)
    logger.error("Todas as APIs externas falharam (%s). Usando contingência bíblica interna.", " | ".join(errors))
    return _local_biblical_fallback(system_prompt, user_prompt)
