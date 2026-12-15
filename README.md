# 📖 Bot Bíblico JP — 100% na Nuvem (Telegram + GitHub Actions)

Bot de Telegram bíblico completo para a família (**Jeff**, **Maíra** e **Maria Luísa**), rodando **100% na nuvem pelo GitHub Actions** (PC desligado, celular desligado) com **Playlist automática em Grupo com Tópicos**, **áudio com voz diferente pra cada pessoa** e **memória metódica** para nunca repetir tema em menos de 7 dias.

---

## 1. O que você precisa configurar (só 1 vez, 5 minutos)

### Passo 1 — Criar o Bot no Telegram
1. Abra o **@BotFather** no Telegram.
2. Envie `/newbot`, escolha o nome (ex: `Bot Bíblico JP`) e o usuário terminado em `bot`.
3. Copie o **Token** gerado (nunca cole no código!).

### Passo 2 — Pegar a chave gratuita da IA (Gemini)
1. Acesse [Google AI Studio](https://aistudio.google.com/apikey) e clique em **Create API key**.
2. Copie a chave gerada. *(Se preferir, o bot também aceita `OPENAI_API_KEY` ou `GROQ_API_KEY`.)*

### Passo 3 — Subir no GitHub e colocar os Secrets
1. Crie um repositório **privado** no GitHub (ex: `bot-biblico-jp`).
2. Suba todos os arquivos desta pasta para o repositório.
3. No GitHub, vá em **Settings → Secrets and variables → Actions → New repository secret** e crie:
   - `TELEGRAM_BOT_TOKEN` → token do @BotFather
   - `GEMINI_API_KEY` → chave do Google AI Studio
4. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions** e salve (necessário para o bot salvar `data/memory.json` e `data/config.json`).

### Passo 4 — Criar o Grupo com Tópicos (Playlist) no Telegram
1. Crie um **Grupo** no Telegram (ex: `Família Bíblica JP`).
2. Abra as configurações do grupo e ative **Tópicos**.
3. Adicione o seu bot no grupo como **Administrador** (com permissão de *Gerenciar Tópicos*).
4. Envie `/criarplaylist` no grupo.
   - Em até 5 minutos (ou clicando em **Actions → Bot Bíblico JP → Run workflow** no GitHub), o bot cria **todas as 18 pastas (Tópicos)** sozinho!
5. Para ativar a mensagem profunda das **23h00 só pro Jeff**, abra o **chat privado** com o bot e envie `/privado`.

Pronto! A partir daí tudo funciona sozinho na nuvem.

---

## 2. Horários Automáticos (Horário de Brasília)

| Horário | Para quem | Destino | Foco |
|---|---|---|---|
| **07h00** | Jeff | 📖 Versículo do Dia + Pasta do tema | Bom dia + roleta |
| **07h05** | Maíra | 📖 Versículo do Dia + Pasta do tema | Bom dia + roleta |
| **07h10** | Maria Luísa | 📖 Versículo do Dia + Pasta do tema | Bom dia + historinha infantil |
| **14h00** | Jeff | 📖 Versículo do Dia + Pasta do tema | Mentalidade / Prosperidade / Sabedoria |
| **14h05** | Maíra | 📖 Versículo do Dia + Pasta do tema | Paz / Força / Autoestima |
| **14h10** | Maria Luísa | 📖 Versículo do Dia + Pasta do tema | Educação / Amizade / Bondade |
| **21h50** | Maíra + Maria Luísa | 📖 Versículo do Dia + 🌙 Boa Noite | Boa noite calma + historinha de dormir |
| **21h55** | Jeff + Maíra | 📖 Versículo do Dia + ❤️ Amor | Casal, família, perdão e paz no lar |
| **23h00** | **Só Jeff** | **Somente Privado do Jeff** | Evolução mental, alma e visão próspera |

---

## 3. Comandos Disponíveis

- `/jeff`, `/maira`, `/marialuisa` — Roleta automática no formato longo (3 a 5 min)
- `/sermao [tema]` — Sermão completo de 4 a 5 minutos
- `/personagem [nome]` — História, padrão de vida, erros, acertos e o que copiar hoje
- `/conhecer [nome]` — Estudo profundo de 7 dias do personagem (avança 1 dia por chamada)
- `/jornada [tema]` — Jornada de 7 dias sobre o mesmo tema (Dia 1 ao Dia 7)
- `/pergunta [texto]` — Pergunta livre
- `/perguntaoculta` — Pergunta que quase ninguém faz (sem repetir)
- `/detalhe` — 1 detalhe pequeno num versículo famoso que 99% não vê
- `/meconfronta` — Pergunta direta que obriga a pensar
- `/conexao [versículo]` — Como 3 versículos se conectam
- `/espelho` — Puxão de orelha com amor
- `/bomdia` | `/boanoite` | `/desafio`
- `/audio` — Gera áudio calmo (voz específica de cada perfil) e arquiva em **🎧 Áudios**
- `/playlist [filtro]` — Mostra os 10 últimos com botões clicáveis (`#001`, `#002`...)
- `/historico` — Contagem por pessoa, último tema e o que ainda falta
- `/criarplaylist` — Cria todos os 18 tópicos no grupo
- `/privado` — Registra o chat privado do Jeff para a mensagem das 23h00

Embaixo de toda resposta aparecem 3 botões rápidos:
`🎧 Gerar Áudio` | `🔁 Outro Tema` | `📁 Ver Playlist`
