# VYBE 2.12.0 — Player, telas auxiliares e movimento

Três etapas nesta versão: o player em tela cheia (04), as telas auxiliares (08
e 09) e a revisão de movimento e estados (10). Com isso, nenhuma tela do app
fica fora do tema.

## 04 — Player em tela cheia

**O problema:** o player, a bandeja da fila e o catálogo de categorias forçavam
texto branco e uma paleta roxa fixa em qualquer tema. Era o último ponto que
ignorava a cor escolhida — e no tema claro o resultado era texto branco sobre
cinza.

**O que mudou**
- A regra que fixava a paleta saiu. Player, bandeja e catálogo usam `--tx`,
  `--mu`, `--s1`… como o resto do app.
- A lavagem de cor continua vindo da capa (`--c1`), mas agora some no fundo do
  tema sem emenda: `color-mix` mistura a cor da capa com `--bg` até 86% da
  altura. Antes o gradiente terminava no meio da tela e deixava uma faixa.
- O véu escuro do fundo (bloco 2.7) existia só para o player sempre escuro. No
  tema claro ele apagava a tela inteira; agora vira um brilho branco no topo.
- Capa com borda de 1px e sombra mais curta; coração sem a caixa herdada do
  botão base; progresso com trilho do tema, preenchimento no acento e alça
  sempre visível no toque (antes só aparecia com mouse).
- Play no acento, raio 20 (mesma família do mini player), sem o brilho exagerado.
- **Vinil** ganhou aro escuro de 10px — antes era só a capa redonda girando.
- **Minimal** centra o bloco de texto em vez de empurrá-lo para o rodapé.
- Folha de ajustes do player: os títulos de seção herdavam branco fixo e
  sumiam no tema claro. Agora usam `--tx`, e as pílulas usam `--s2`/`--ac`.

## 08 e 09 — Telas auxiliares

- **Arquivos**: as três linhas de status (cache, downloads, cofre) eram caixas
  dentro do cartão — e uma delas aparecia vazia. Viraram texto; linha vazia não
  aparece.
- **Importar/Arquivos**: a área de soltar arquivo usa `--s2` com borda
  tracejada do tema e fica no acento ao passar por cima.
- **Overlays**: cartão do bloco 7.0, ícone em chip, prévia com borda de 1px,
  campos e seletores na superfície do tema. O título estava em caixa alta no
  HTML ("PERSONALIZAR OVERLAY DE MÚSICAS") e virou caixa de frase.
- Ação secundária agora é pílula de contorno em Configurações, Sistema,
  Arquivos e Overlays — igual a Downloads.

## 10 — Movimento e estados

- Durações declaradas uma vez (`--dur-1`, `--dur-2`, `--ease`) e aplicadas a
  listas, abas, chips e cartões.
- Esqueleto de carregamento visível no tema claro (antes era `--s1`/`--s3`,
  quase invisível sobre branco).
- Um único anel de foco (`:focus-visible`) no acento para todo o app.
- `prefers-reduced-motion` desliga as animações de destaque de quem pediu isso
  no sistema.

## Verificação

- **428 testes OK**, incluindo `tests/test_player_aux_212.py` (18 casos): paleta
  fixa ausente, player nos tokens, lavagem sem emenda, vinil com aro, status sem
  caixa, pílula de contorno, esqueleto no claro, foco único e ids preservados.
- **Auditoria CDP: 18 telas × 7 resoluções → 0 problemas.** O player entrou na
  auditoria; o medidor passou a ignorar conteúdo de `<details>` fechado (que
  continua no DOM e inflava a conta de "conteúdo atrás da barra").
- Conferido em 320, 390 e 768px, escuro e claro, nos quatro estilos de player.

## Ainda pendente

Nada do prompt mestre ficou de fora desta rodada; o que resta é polimento
opcional (microinterações de capa e transições entre abas).
