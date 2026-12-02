# Motor de recomendações — 1.0.2

Este documento descreve o motor de recomendações do VYBE a partir da versão 1.0.2:
o que ele olha, como decide, o que mudou em relação ao motor anterior e como os
números abaixo foram medidos.

Tudo roda no aparelho, em Python, sobre o SQLite local. Nenhuma API paga, nenhuma
chave, nenhum servidor de recomendação. As únicas consultas externas são de
metadados do catálogo público do Deezer (nome de artista, álbum, gênero e o chart
de gênero) — e só quando o aparelho está em modo streaming.

## O problema do motor anterior

A versão 1.0 escolhia bem entre as músicas **que já estavam na biblioteca**: somava
afinidade, similaridade, artista, popularidade e novidade. Fora da biblioteca, a
descoberta usava só três artistas (os mais ouvidos, os relacionados e o último
tocado) e nada mais. O resultado era previsível demais: as mesmas faixas, os mesmos
artistas, e a sensação de "o app só repete o que eu já ouço".

## O que o motor olha agora

| Sinal | De onde vem | Para que serve |
|---|---|---|
| `afinidade` | eventos (`play`, `fim`, `favor`, `add_playlist`, `pulou`, `desfavor`) + biblioteca | quanto você gosta daquela faixa |
| `artista` | eventos e biblioteca, por artista normalizado | quanto você gosta daquele artista |
| `genero` | metadados do catálogo (`artistas_meta`) | ponte para artistas que você ainda não ouve |
| `similaridade` | título (tokens) e artista | faixas parecidas com as que você ouviu |
| `transicao` | pares de reproduções na mesma sessão (até 40 min) | "depois desta, costuma vir aquela" |
| `coocorrencia` | bibliotecas de **outras contas** do aparelho | o que combina, mesmo sem histórico seu |
| `popularidade` | reproduções na casa toda | o que funciona para todo mundo |
| `novidade` | `1/sqrt(1 + tocadas)` | espaço para o que você ainda não ouviu |
| `frescor` | dias desde a última reprodução | redescoberta de faixas esquecidas |
| `ignorados` | impressões sem clique (14 dias) | castigo para o que aparece e ninguém toca |

Cada sinal é normalizado de 0 a 1 dentro do conjunto de candidatos, então o peso de
cada um vale o mesmo em qualquer biblioteca, grande ou pequena.

### Modos

O usuário escolhe o modo em Configurações → Recomendações. O padrão é `equilibrado`.

| Peso | familiar | equilibrado | explorar |
|---|---|---|---|
| afinidade | 0.42 | 0.30 | 0.16 |
| artista | 0.16 | 0.12 | 0.08 |
| gênero | 0.04 | 0.10 | 0.16 |
| similaridade | 0.10 | 0.12 | 0.10 |
| transição | 0.04 | 0.08 | 0.06 |
| coocorrência | 0.04 | 0.08 | 0.12 |
| popularidade | 0.08 | 0.09 | 0.06 |
| novidade | 0.02 | 0.06 | 0.16 |
| frescor | 0.06 | 0.05 | 0.06 |

### Diversidade (MMR)

A lista final passa por MMR (maximal marginal relevance): cada escolha considera a
nota **e** o quanto ela se parece com o que já entrou na lista. As cotas por nível:

| Nível | λ | faixas por artista | por gênero | por álbum |
|---|---|---|---|---|
| baixa | 0.88 | 3 | 3 | 3 |
| média (padrão) | 0.72 | 2 | 2 | 2 |
| alta | 0.52 | 1 | 1 | 1 |

Quando a cota impede completar a lista, o motor relaxa a cota em vez de devolver
menos música — diversidade não pode virar lista vazia.

### Explicação

Cada item volta com `motivo` (o texto que o painel mostra) e `sinais` (o peso de
cada componente). Os motivos possíveis: "Você ouve bastante", "Mais de X",
"Do gênero Y", "Parecida com Z", "Costuma vir depois de X", "Combina com o que você
ouve", "Popular no VYBE", "Redescubra" e "Sugestão do VYBE".

## Descobertas fora da biblioteca

O motor agora junta candidatos de cinco fontes, em vez de três artistas:

1. top tracks de até 5 artistas do perfil;
2. artistas relacionados (Deezer) dos 3 principais;
3. chart do gênero mais ouvido (e do segundo);
4. faixas de álbum dos 2 principais artistas (deep cuts, não só os hits);
5. o artista da última música tocada.

São até 120 candidatos, ranqueados pelo mesmo motor (com `origem` e `via` guardados
para o motivo) e então **resolvidos** para um vídeo do YouTube antes de aparecer no
painel.

### Resolvedor com memória

A tabela `resolucoes_catalogo` guarda o resultado de cada busca por
(artista, título):

* acerto vale **7 dias** — a mesma descoberta não dispara busca de novo;
* falha vale **1 dia** — dá para tentar amanhã sem castigar o usuário agora;
* status possíveis: `ok`, `sem_resultado`, `duracao_estranha`, `duracao_diferente`,
  `versao_errada`.

Filtros de segurança da resolução:

* duração do vídeo fora de 30 s–15 min é descartada (compilado, tutorial, trecho);
* diferença de duração acima de ±8 s ou ±5% em relação ao catálogo é descartada;
* `cover`/`karaoke` no título do vídeo é descartado quando a faixa pedida é o original.

## Rádio

`GET /api/radio` monta a fila em volta de um artista: primeiro o que já é seu
daquele artista, depois top tracks + artistas relacionados + chart do gênero, e por
fim o ranking da biblioteca. Tudo sem repetir o que está na fila ou tocando.

## Autoplay (rádio contínua, sem escolha do usuário)

Com o autoplay ligado a fila nunca fica vazia: o player enche a fila **antes** de
esvaziar (`AUTOPLAY_FOLGA = 3`) e a mistura é automática:

* o ranking do motor (biblioteca) forma a base da fila;
* uma descoberta a cada três faixas entra quando dá para tocar de fora — streaming,
  com rede e descobertas ligadas nas preferências;
* se o motor não tiver o que sugerir, a reserva sai da própria biblioteca.

Nada repetido (as últimas 8 do histórico, a fila inteira e a faixa atual ficam de
fora), nada de artista banido, nada que não toque agora (sem arquivo baixado e sem
streaming). Se nada estiver disponível, o player espera e tenta de novo em até 60 s
— nunca trava e nunca fica em silêncio por causa do motor.

## Impressões e feedback

* Ao listar sugestões, o servidor grava a impressão (`impressoes_reco`).
* Tocar uma sugestão, guardar em playlist ou pedir "mais como isto" marca o clique.
* Quatro impressões sem clique derrubam a faixa; um clique zera o castigo.
* "Não mostrar" grava `desfavor`; "banir artista" tira o artista de tudo.
* "Recomeçar meu gosto" apaga eventos, impressões, bans e preferências — a
  biblioteca e as playlists continuam intactas.

## API

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/recomendacoes?limite=&modo=&superficie=` | ranking da biblioteca + `motivo`/`sinais` |
| GET | `/api/descobertas?limite=&forcar=&modo=` | faixas de fora da biblioteca, já resolvidas |
| GET | `/api/radio?artista=&vid=&limite=&modo=` | fila contínua em volta de um artista |
| GET | `/api/recomendacoes/preferencias` | modo, diversidade, descobertas, banidos, sementes |
| PUT | `/api/recomendacoes/preferencias` | salva modo/diversidade/sementes; `recomecar: true` zera o gosto |
| POST | `/api/recomendacoes/feedback` | `gostei`, `nao_gostei`, `mais_como_isto`, `clique`, `banir_artista`, `desbanir_artista` |

## Privacidade

* Nada sai do aparelho para decidir recomendação: o cálculo é local.
* `eventos`, `impressoes_reco`, `preferencias_reco` e `artistas_banidos` são por
  conta e entram na exportação LGPD (`/api/conta/dados`), no backup e na exclusão
  de conta.
* `faixas_meta`, `artistas_meta` e `resolucoes_catalogo` são metadados públicos do
  catálogo, sem `uid`.
* Modo offline: sem streaming, `/api/descobertas` devolve lista vazia e nenhuma
  consulta externa é feita. As recomendações da biblioteca continuam funcionando.

## Como os números foram medidos

`ferramentas/avaliar_recomendador.py` monta um catálogo e um público sintéticos,
esconde a parte final do histórico de cada conta e mede o que o motor acerta com o
resto. Metade das contas muda de gosto no último terço do período — é isso que
separa um motor que repete o passado de um que também arrisca.

```bash
python ferramentas/avaliar_recomendador.py                  # padrão: 30 contas, 420 faixas, 3 dobras
python ferramentas/avaliar_recomendador.py --usuarios 40 --dobras 4
python ferramentas/avaliar_recomendador.py --relatorio docs/recomendador-1.0.2.md
```

* **acerto@10** — contas com pelo menos uma faixa do holdout na lista;
* **recall@10** — fatia do holdout que apareceu na lista;
* **cobertura** — faixas distintas recomendadas / catálogo;
* **artistas/lista** — artistas distintos por lista;
* **novidade** — −log2 da popularidade média das escolhas (maior = menos óbvio);
* **repetição** — listas com artista repetido.

O alvo do teste é o que a conta tocou depois do corte, **menos** o que ela já estava
tocando nas 6 h anteriores (isso nenhum motor deve recomendar de novo).

Para comparar com outra versão do motor:

```bash
python ferramentas/comparar_baseline.py                 # motor do HEAD × 1.0.2
python ferramentas/comparar_baseline.py --ref v1.0.1 --modo explorar
```

## Resultado (catálogo sintético, 420 faixas, 30 contas, 3 dobras)

O alvo do holdout ignora o que a conta tocou nas 6 h anteriores ao corte: cobrar a
repetição imediata premiava justamente quem desrespeita a regra anti-repetição.

| modo | diversidade | acerto@10 | recall@10 | cobertura | artistas/lista | novidade | repetição |
|---|---|---|---|---|---|---|---|
| familiar | média | 0.977 | 0.421 | 0.252 | 9.3 | 6.3 | 0.61 |
| familiar | alta | 0.954 | 0.370 | 0.224 | 10.0 | 6.2 | 0.01 |
| equilibrado | média | 0.977 | 0.413 | 0.276 | 9.3 | 6.3 | 0.59 |
| equilibrado | alta | 0.954 | 0.358 | 0.245 | 10.0 | 6.2 | 0.01 |
| explorar | média | 0.874 | 0.271 | 0.383 | 9.5 | 6.9 | 0.47 |
| explorar | alta | 0.805 | 0.241 | 0.374 | 10.0 | 6.9 | 0.00 |

Descobertas (faixas fora da biblioteca de treino):

| modo | faixa no holdout | artista no holdout | artistas novos |
|---|---|---|---|
| familiar | 0.21 | 0.55 | 7.07 |
| equilibrado | 0.16 | 0.31 | 7.55 |
| explorar | 0.16 | 0.31 | 7.64 |

Piso de comparação (sortear dez faixas do próprio histórico da conta):
acerto@10 0.920 · recall@10 0.296.

## Comparação com o motor 1.0.1

`ferramentas/comparar_baseline.py` roda o motor anterior direto do git (`HEAD`) no
mesmo holdout:

| métrica | 1.0.1 | 1.0.2 familiar | 1.0.2 equilibrado | 1.0.2 explorar |
|---|---|---|---|---|
| acerto@10 | 0.977 | 0.977 | 0.977 | 0.874 |
| recall@10 | 0.438 | 0.421 | 0.413 | 0.271 |
| cobertura | 0.448 | 0.252 | 0.276 | 0.383 |
| artistas/lista | 6.7 | 9.3 | 9.3 | 9.5 |
| novidade | 7.36 | 6.3 | 6.3 | 6.9 |
| repetição de artista | 1.00 | 0.61 | 0.59 | 0.47 |

### Como ler (sem enfeite)

* **Ganho claro em diversidade**: a repetição de artista cai de 1.00 para ~0.6 (e a
  zero com diversidade alta), e cada lista passa de 6,7 para 9,3 artistas. Era a
  reclamação original — "o app só repete os mesmos artistas" — e é o que o motor
  novo resolve de fato.
* **Relevância praticamente empatada** no modo familiar: 0.421 contra 0.438 de
  recall@10 (uma faixa a mais a cada 59 contas), com o piso de sorteio em 0.296.
* **Cobertura e novidade ficaram abaixo do 1.0.1** neste banco sintético: 0.276
  contra 0.448 de cobertura no modo equilibrado. A causa é o peso de popularidade e
  coocorrência: as mesmas faixas populares da casa aparecem para todo mundo, o que
  concentra as listas. Não é número inventado para agradar — é o que o backtest diz,
  e o ajuste está na lista de próximos passos (normalizar popularidade por posição em
  vez de min-max e reduzir o peso de coocorrência).
* **`explorar` faz o que promete**: cobertura 0.383 (a maior) e novidade 6.9, ao custo
  de recall — é o modo para quem prefere descobrir a reouvir.
* **Descobertas**: `explorar` traz 7.64 artistas novos por lista contra 7.07 do
  familiar, e o holdout confirma que as faixas sugeridas de fora aparecem no que a
  conta toca depois.

## Próximos passos

1. Normalizar `popularidade` por posição (rank) em vez de min-max: hoje a faixa mais
   tocada da casa vira 1.0 e aparece na lista de todo mundo, o que derruba a cobertura
   no backtest (0.276 contra 0.448 do motor 1.0.1).
2. Reduzir o peso de `coocorrencia` no modo equilibrado (0.08 → 0.04) e medir de novo.
3. Comparar com dados reais: o app já grava `eventos` e `impressoes_reco`; com duas
   semanas de uso dá para rodar o mesmo backtest com o histórico de verdade.
4. Usar o clique/impressão para calibrar os pesos por conta (hoje só há castigo).

## Limites conhecidos

* O catálogo de candidatos depende do Deezer; se ele responder vazio, a descoberta
  volta vazia (a recomendação da biblioteca não é afetada).
* A resolução para o YouTube é a parte mais frágil: quando o vídeo não bate em
  duração, a faixa é descartada em silêncio — de propósito, para não tocar a
  música errada.
* Os números acima vêm de dados sintéticos: servem para comparar versões do motor
  entre si, não para prever o gosto de uma pessoa real.
