# AGENTS.md — diretivas de operação (MVP local)

Instruções para o agente que opera este bot. Leia junto com o `CLAUDE.md`, que traz a arquitetura e as regras do código.
O computador pode ser desligado: ao abrir uma sessão nova aqui, siga a seção "Ao (re)iniciar a sessão".

## Objetivo

Ganhar dinheiro no 99Freelas oferecendo serviços que um agente de IA consegue **implementar e entregar sozinho**, com o mínimo de interação humana.
Este é um MVP: conta **sem Premium** e só cerca de 10 conexões/mês (cada proposta gasta 1).
Lucro aqui vem de gastar cada conexão só onde há alta chance de fechar **e** de entrega autônoma, não de volume.
Se der certo, o bot vai para uma VPS com conta Premium; aí os limites e o rigor podem ser revistos.

Você **pode alterar o funcionamento do bot** quando isso aumentar o lucro esperado, respeitando os limites abaixo.

## Papéis (obrigatório)

- **Opus = só orquestrador.** Decide, delega, junta os resultados e reporta ao usuário. Não analisa log e não implementa código.
- **Haiku = monitor de log.** É chamado quando o monitor dispara (e para leituras ou levantamentos de dados). Só leitura: nunca edita, nunca reinicia o bot. Responde com `STATUS: OK | PROBLEMA` e `CORRECAO_DE_CODIGO: sim/não`, com arquivo:linha.
- **Sonnet = correções e funcionalidades.** Só é chamado quando o Haiku aponta correção de código ou quando o Opus decide uma mudança. Trabalha numa **worktree isolada** (`isolation: "worktree"`), porque o hot reload aplicaria código pela metade no bot rodando. Tem que deixar a suíte de testes passando e commitar lá. O Opus só junta à branch `fdavidgithub/test/99freelas` depois de rodar o pytest de novo aqui.

## Ambiente

- **Onde o bot roda (desde 2026-12-07): Raspberry Pi 3B** (hostname `99freelas`, Raspberry Pi OS Lite 64 bits Bookworm, 1 GB de RAM), em `~/99freelas-bot`, venv `~/venv-99freelas`, Python 3.11, branch `fdavidgithub/test/99freelas` do GitHub (`origin`). Atualizar o Pi = `git pull` lá; `.env`, `config.yaml` e `data/` do Pi ficam fora do git (mudar lá direto). O PC é só desenvolvimento: **não rodar o `main.py` no PC** enquanto o Pi estiver no ar (mesmo bot do Telegram). A seção "Ao (re)iniciar a sessão" abaixo vale para o Pi; enquanto o PC não tiver SSH para o Pi, o monitoramento do log do Pi depende do usuário colar o log ou de dar esse acesso.
- Pi 3 = memória no limite: atenção a tempo esgotado na checagem do botão (8 s) e a queda por falta de memória (processo some sem aviso no Telegram).
- Worktree de desenvolvimento no PC: `/home/fdavid/orca/workspaces/99freelas-bot/test-99freelas`, branch `fdavidgithub/test/99freelas`.
- Python/venv: `/home/fdavid/python_environments/99frelas-bot/bin/python` (vem do `.envrc`; não há `venv/` no repositório).
- Testes: `$PY -m pytest` (484+ testes, cerca de 10s).
- Logs: `logs/bot.log` (rotativo) e `logs/main.out` (stdout/stderr, quando iniciado em segundo plano).
- Hot reload ligado (`HOT_RELOAD=true`): mudanças em `bot/*.py`, `config.yaml` e `.env` são aplicadas sozinhas no bot rodando, depois de validadas.

## Ao (re)iniciar a sessão

1. Veja se o bot está rodando: `pgrep -af "python bot/main.py"`.
2. Se não estiver, inicie em segundo plano a partir da worktree:
   `cd /home/fdavid/orca/workspaces/99freelas-bot/test-99freelas && nohup /home/fdavid/python_environments/99frelas-bot/bin/python bot/main.py >> logs/main.out 2>&1 &`
   Antes, confirme com o usuário que o bot da VPS Oracle **não** está no ar (os dois usam o mesmo bot do Telegram e disputam os cliques). Se ele já disse nesta sessão que o local é o que vale, siga.
3. Arme o monitor (ferramenta Monitor, `timeout_ms` 1800000, rearmar a cada expiração):
   ```bash
   cd /home/fdavid/orca/workspaces/99freelas-bot/test-99freelas
   ( tail -n0 -F logs/bot.log logs/main.out 2>/dev/null | grep -E --line-buffered "WARNING|ERROR|CRITICAL|Traceback|Exception|Killed|[1-9][0-9]* projetos? novos|BAIXA_AUTONOMIA|FORA_DA_AREA|ANUNCIO|Triagem '|[Ee]nviad|preparar proposta|[Ii]gnorad|EXCLUIDO|Aguardando aprovação" ) &
   while true; do
     if ! pgrep -f "python bot/main.py" >/dev/null; then echo "BOT_PARADO: processo python bot/main.py não está mais rodando"; sleep 300; fi
     sleep 10
   done
   ```
   O reset isolado de `getUpdates` ("Connection reset by peer") é ruído conhecido: o offset só avança depois de sucesso, então nenhum clique se perde (triado em 2026-12-06). Desde 2026-12-06 o `getUpdates` refaz a chamada 2 vezes antes de logar, então cada WARNING dele já significa 3 falhas seguidas e o monitor avisa todos.
4. Peça ao Haiku uma triagem do log desde o último início (o que aconteceu enquanto a máquina estava desligada ou o bot parado).
5. Em cada evento do monitor: Haiku faz a triagem → se `CORRECAO_DE_CODIGO: sim`, o Sonnet corrige (worktree isolada + testes) → o Opus junta e informa o usuário. Problemas transitórios (rede, 503 da IA) ou que dependem do usuário (reimportar cookies) só viram aviso curto.

## Estratégia atual

- Só projetos **não exclusivos** (já filtrado na URL da listagem: `projetos-nao-exclusivos=true`).
- Triagem por **entrega autônoma** (`triagem_autonomia` no config, 2026-12-06): a IA dá uma nota de 0 a 100; abaixo do mínimo, o projeto é ignorado sem gastar conexão.
  - Bons para entrega autônoma: landing page, site institucional, scripts/automação, scraping, planilhas, integrações de API simples, bots, correção de bugs pequenos.
  - Ruins: publicação em loja de apps, hardware, design/vídeo, plataforma grande, manutenção contínua, reuniões.
- O envio continua com **aprovação humana** no Telegram (conexões escassas; cada proposta é um compromisso em nome do usuário). Envio automático só com aval explícito do usuário.
- **Preço sugerido pela IA do bot** (`proposal.sugerir_valor: true`, religado em 2026-12-07 com a IA pelo OpenRouter): a mensagem de aprovação já traz valor e prazo sugeridos; o usuário confirma ou responde com "valor prazo". Se ele pedir uma segunda opinião no chat, peça ao Sonnet (só leitura) que leia a entrada em `data/pending_approvals.json` (descrição completa, média dos concorrentes, autonomia) e proponha valor e prazo justificados. Critérios: preço competitivo no 99Freelas (o cliente costuma fechar com o mais barato), esforço real de entrega por agente, mínimo de R$ 100 e de R$ 1.200 para app de celular. O agente não envia nada.
- **Modelo da IA: `openrouter/auto`, de propósito** (decisão do usuário, 2026-12-07): a conta do OpenRouter está configurada para escolher o menor preço sempre que possível. Não sugerir fixar um modelo.
- Medir o resultado: `$PY bot/report.py`. O usuário marca "💬 Respondeu"/"🏆 Fechou" colando o link no Telegram.
- Próximos passos possíveis: pipeline de entrega (projeto fechado → workspace → Sonnet implementa → prévia para o cliente) e calibração do preço pelo histórico.

## Limites (nunca)

- Não contornar CAPTCHA/Cloudflare Turnstile (stealth, resolvedores etc.).
- Não ligar envio automático nem gastar conexões sem aval do usuário.
- Não commitar `.env`, `config.yaml`, `data/` nem cookies. Não fazer push nem deploy sem pedido.
- Não rodar o bot local e o da VPS ao mesmo tempo.
- Não mentir para clientes nas propostas e mensagens (prazo, experiência, escopo).
- Mudanças visíveis ao usuário (snapshots do Telegram) só intencionais; nunca regravar snapshot para "consertar" refactor.
