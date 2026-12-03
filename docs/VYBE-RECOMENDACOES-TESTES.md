# Recomendações 1.0.2 — o que foi testado

Registro do que a versão 1.0.2 mudou no motor de recomendações e como isso foi
verificado. O desenho do motor está em `docs/recomendador-1.0.2.md`; aqui ficam os
testes, os números e o que ainda não foi validado.

## Como rodar

```bash
# suíte inteira (Python 3.11)
cd app/src/main/python && python -m unittest discover -s tests

# sintaxe do painel
node --check app/src/main/assets/bot-musica/js/painel.js
node --check app/src/main/assets/bot-musica/js/social.js

# backtest do motor
python ferramentas/avaliar_recomendador.py
python ferramentas/comparar_baseline.py            # motor do HEAD × 1.0.2
```

## Resultado da suíte

* 636 testes, todos passando (`Ran 636 tests ... OK`), ~57 s.
* `node --check` limpo em `painel.js` e `social.js`.

## Arquivos de teste novos ou ampliados

| Arquivo | O que cobre |
|---|---|
| `tests/test_recomendador_v2.py` | perfil por artista/gênero, transição A→B, coocorrência entre contas, modos, MMR, banidos, cache por contexto, cold start, impressões/cliques |
| `tests/test_reco_api.py` | `/api/recomendacoes`, `/api/descobertas`, `/api/radio`, preferências, feedback, validação e privacidade por conta |
| `tests/test_reco_ui.py` | card de preferências, chips de rádio, cold start, rótulos de acessibilidade |
| `tests/test_catalogo_extra.py` | gênero/álbum do Deezer, cache e resposta em formato `{"data": [...]}` |
| `tests/test_autoplay_continuo.py` | fila com folga, sem repetir, sem banido, descobertas automáticas, offline, laço do player sem silêncio |
| `tests/test_avaliar_recomendador.py` | o próprio avaliador: holdout, métricas no intervalo, relatório Markdown |
| `tests/test_recomendador.py` | (existente) afinidade, pulo, similaridade, cotas, cache, decaimento |

## Autoplay

17 testes em `tests/test_autoplay_continuo.py`. Os casos que importam:

* a fila é enchida **antes** de esvaziar (`AUTOPLAY_FOLGA = 3`) e não passa disso;
* nada repetido entre fila, faixa atual e as últimas 8 do histórico;
* artista banido nunca entra, mesmo quando sobra só ele (aí a fila fica vazia de
  propósito e o player espera);
* com descobertas ligadas e streaming, entra uma descoberta a cada três faixas;
* offline ou sem streaming, o motor não chama o catálogo e usa só a biblioteca;
* falha do catálogo cai para a biblioteca em vez de derrubar o player;
* o laço `loop_player` enche a fila sozinho, sem esperar pedido do painel.

## Backtest

Números completos e comparação com o motor 1.0.1 em `docs/recomendador-1.0.2.md`.
Resumo do que o holdout sintético mostra:

* repetição de artista: 1.00 (1.0.1) → 0.59 (equilibrado) → 0.01 (diversidade alta);
* artistas por lista: 6.7 → 9.3;
* recall@10 no modo familiar: 0.438 → 0.421 (praticamente empatado, piso 0.296);
* cobertura e novidade **piores** que o 1.0.1 no banco sintético (0.276 contra 0.448)
  — registrado como próximo passo, não maquiado.

## Smoke test (servidor local)

Rodado de verdade com `BOT_DATA_DIR=/tmp/vdados_smoke BOT_LOCAL_ANDROID=1 PORT=8932
python bot.py`, com os arquivos do painel copiados para o diretório de dados:

* servidor sobe sem erro de import (o banco e as pastas são criados);
* `GET /` responde 200 e o HTML já traz `#reco-card` e `#reco-cold` (a rádio é
  automática desde a 1.0.3, então `#reco-chips` não existe mais);
* `/openapi.json` lista 138 rotas, incluindo `/api/recomendacoes`,
  `/api/descobertas`, `/api/radio`, `/api/autoplay` e
  `/api/recomendacoes/preferencias` (e `/feedback`);
* sem sessão, as rotas de dados respondem 401 (autenticação intacta).

## Roteiro manual pendente (no aparelho)

O que depende de conta logada e não dá para automatizar aqui:

1. Início: "Feito para você" e "Descobertas" aparecem; sem rede, Descobertas fica
   vazia sem erro.
2. Card: "mais como isto" e "não mostrar" respondem e a lista muda.
3. Configurações → Recomendações: trocar modo e diversidade muda a ordem; banir
   artista remove o artista; "Recomeçar meu gosto" zera o perfil.
4. Cold start: escolher 3 artistas muda a lista.
5. Rádio de um artista: faixas locais e depois relacionadas/gênero.
6. Autoplay: fila nunca fica vazia, não repete, respeita banidos.
7. Offline: Início carrega com a biblioteca; descobertas devolvem `[]`.
8. LGPD: `/api/conta/dados` traz preferências e impressões; excluir conta apaga.

## Não validado

* **APK release**: não compilado neste ambiente (falta SDK/Chaquopy configurados);
  o passo a passo está em `AGENTS.md` (seção "Build 1.7.5+").
* **Dados reais**: todos os números de qualidade vêm de catálogo sintético. Servem
  para comparar versões do motor entre si, não para prever o gosto de uma pessoa.
* **Descobertas com rede**: os testes usam dublês; a resolução real para o YouTube
  depende de rede e não roda na suíte.
