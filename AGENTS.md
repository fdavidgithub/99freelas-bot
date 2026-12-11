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
- **Sonnet = correções e funcionalidades.** Só é chamado quando o Haiku aponta correção de código ou quando o Opus decide uma mudança. Trabalha numa **worktree isolada** (`isolation: "worktree"`), porque o hot reload aplicaria código pela metade no bot rodando. Tem que deixar a suíte de testes passando e commitar lá. O Opus só junta à branch `fdavidgithub/test/99freelas` depois de rodar o pytest de novo aqui; depois faz `git push` (autorizado pelo usuário em 2026-12-07) e `git pull` no Pi, e confere no log do Pi o hot reload.

## Ambiente

- **Onde o bot roda (desde 2026-12-07): Raspberry Pi 3B** (hostname `freelas`, acesso `ssh freelas` desde 2026-12-07 11:15 — antes era `99freelas`; Raspberry Pi OS Lite 64 bits Bookworm, 1 GB de RAM), em `~/99freelas-bot`, venv `~/venv-99freelas`, Python 3.11, branch `fdavidgithub/test/99freelas` do GitHub (`origin`). Atualizar o Pi = `git pull` lá; `.env`, `config.yaml` e `data/` do Pi ficam fora do git (mudar lá direto). O PC é só desenvolvimento: **não rodar o `main.py` no PC** enquanto o Pi estiver no ar (mesmo bot do Telegram). Acesso do PC: `ssh freelas` (chave já configurada, sem senha; use `-o BatchMode=yes`). O agente pode ler o log, editar o `config.yaml` do Pi (com backup antes, validando o YAML) e fazer `git pull` lá — autorizado pelo usuário em 2026-12-07.
- Pi 3 = memória no limite: atenção a tempo esgotado na checagem do botão (8 s) e a queda por falta de memória (processo some sem aviso no Telegram).
- Worktree de desenvolvimento no PC: `/home/fdavid/orca/workspaces/99freelas-bot/test-99freelas`, branch `fdavidgithub/test/99freelas`.
- Python/venv: `/home/fdavid/python_environments/99frelas-bot/bin/python` (vem do `.envrc`; não há `venv/` no repositório).
- Testes: `$PY -m pytest` (484+ testes, cerca de 10s).
- Logs: `logs/bot.log` (rotativo) e `logs/main.out` (stdout/stderr, quando iniciado em segundo plano).
- Hot reload ligado (`HOT_RELOAD=true`): mudanças em `bot/*.py`, `config.yaml` e `.env` são aplicadas sozinhas no bot rodando, depois de validadas.

## Ao (re)iniciar a sessão

1. Veja se o bot está rodando no Pi: `ssh -o BatchMode=yes freelas 'ps -eo pid,args | grep "[b]ot/main.py"'`.
2. O bot é um **serviço do systemd no Pi** (`99freelas-bot.service`, desde 2026-12-07): sobe no boot e é religado 30 s depois de cair (`Restart=always`). Saída em `logs/main.out`. Comandos (sudo sem senha no Pi):
   `ssh freelas 'systemctl status 99freelas-bot --no-pager'` · `sudo systemctl restart|stop|start 99freelas-bot` · `journalctl -u 99freelas-bot`.
   Reinício diário às 05:00 (`99freelas-bot-restart.timer`, desde 2026-12-11) libera a memória que o Chromium acumula; sem ele a listagem passou a dar `Page.goto` timeout depois de 4 dias no ar. `systemctl list-timers 99freelas-bot-restart.timer`.
   Nunca iniciar o bot à mão (`nohup`) no Pi: ficariam dois bots no mesmo Telegram. Para parar de verdade, `sudo systemctl stop` (um `kill` sozinho faz o systemd religar). Ao procurar o processo, use `systemctl show -p MainPID 99freelas-bot` em vez de `ps | grep`, que casa com a própria linha do shell.
   Nunca rode o `main.py` no PC nem na VPS Oracle ao mesmo tempo (mesmo bot do Telegram).
3. Arme o monitor (ferramenta Monitor, `timeout_ms` 1800000, rearmar a cada expiração), via SSH:
   ```bash
   ssh -o BatchMode=yes -o ServerAliveInterval=30 freelas 'cd ~/99freelas-bot
   ( tail -n0 -F logs/bot.log 2>/dev/null | grep -E --line-buffered "WARNING|ERROR|CRITICAL|Traceback|Exception|Killed|[1-9][0-9]* projetos? novos|BAIXA_AUTONOMIA|FORA_DA_AREA|RECUSADO|ANUNCIO|Triagem |[Ee]nviad|preparar proposta|[Ii]gnorad|EXCLUIDO|Aguardando aprovação|Hot reload|Interrompido|Sem botão" ) &
   ( tail -n0 -F logs/main.out 2>/dev/null | grep -E --line-buffered "Traceback|Killed|MemoryError|Segmentation" ) &
   while true; do
     if ! ps -eo args | grep -q "[b]in/python bot/main.py"; then echo "BOT_PARADO: main.py não está rodando no Pi"; sleep 300; fi
     free -m | awk "/Mem:/ { if (\$7 < 120) print \"MEMORIA_BAIXA no Pi: \" \$7 \" MB disponíveis\" }"
     sleep 30
   done' || echo "SSH_CAIU: conexão com o Pi perdida (ou monitor expirou)"
   ```
   Cuidado: `pgrep -f "python bot/main.py"` rodado no PC casa com a própria linha de comando do shell — nunca usar o resultado dele para `kill`.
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
- **Config do Pi — conferir depois de qualquer troca do `config.yaml`** (em 2026-12-07 00:20 o arquivo foi substituído e a seção `triagem_autonomia` sumiu sem aviso; a triagem ficou desligada ~11h): `triagem_autonomia: {ativo: true, minimo: 50}` (baixado de 60 em 2026-12-11, pedido do usuário), `proposal.sugerir_valor: true`, `ia_provider: "openrouter"`/`ia_model: "openrouter/auto"`, e no `keywords_include` os termos de 2026-12-07 (`pdf`, `extrato`, `fatura`, `programa`, `desktop`, `csv`, `gráfico`; e de 2026-12-11: `sistema`, `automatiza`, `" ia "`).
- Medir o resultado: `$PY bot/report.py`. O usuário marca "💬 Respondeu"/"🏆 Fechou" colando o link no Telegram.
- Próximos passos possíveis: pipeline de entrega (projeto fechado → workspace → Sonnet implementa → prévia para o cliente) e calibração do preço pelo histórico.

## Limites (nunca)

- Não contornar CAPTCHA/Cloudflare Turnstile (stealth, resolvedores etc.).
- Não ligar envio automático nem gastar conexões sem aval do usuário.
- Não commitar `.env`, `config.yaml`, `data/` nem cookies. Push só da branch `fdavidgithub/test/99freelas` depois de testes passando (autorizado); nada de push na `master` nem deploy na VPS sem pedido.
- Não rodar o bot local e o da VPS ao mesmo tempo.
- Não mentir para clientes nas propostas e mensagens (prazo, experiência, escopo).
- Mudanças visíveis ao usuário (snapshots do Telegram) só intencionais; nunca regravar snapshot para "consertar" refactor.
