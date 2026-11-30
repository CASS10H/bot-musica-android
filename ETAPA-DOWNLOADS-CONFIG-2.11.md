# VYBE 2.11.0 — Downloads, Mais, Configurações e Sistema

Depois do Social (2.9.0) e de Início/Busca/Biblioteca (2.10.0), sobravam as
telas de serviço: Downloads, a central "Mais", Configurações e Sistema. Eram as
últimas com o desenho da 2.6 — cartão com gradiente, sombra e, em dois casos,
cartão dentro de cartão.

## O que mudou

**Cartões**
- Toda tela dessas quatro usa a mesma superfície: `--s1`, borda de 1px, raio 16,
  sem sombra e sem gradiente.
- "Mais" deixou de ser um cartão com outro cartão dentro: o agrupador virou
  layout (sem borda) e a lista é o único cartão.
- Downloads perdeu o cartão de página inteira: o cabeçalho é texto, como na home.

**Cabeçalho de grupo**
- O ícone deixou de ser um traço verde solto com linha embaixo e virou chip de
  32px sobre `--s2`, com o acento dentro. Título em 15,5px/700.
- A linha divisória do cabeçalho saiu: o espaço já separa.

**Downloads**
- Título, resumo e ações no topo, sem caixa. "Atualizar", "Verificar" e
  "Apagar todos" são pílulas de contorno; o vermelho fica só no texto.
- "Modo offline" e "Espaço usado" viraram seções com borda, não caixas aninhadas.
- A lista de músicas usa separadores de 1px em vez de linhas em caixa. A faixa
  que está tocando não pinta mais um bloco: o título no acento já indica.
- Interruptor do modo offline legível no tema claro (trilho escuro).

**Mais**
- Cabeçalho com kicker, título de 23px e descrição, sem cartão.
- As etiquetas "Áudio" e "Biblioteca" viraram pílulas de contorno.
- Cada item: ícone em chip de 34px, título 14/700, descrição 12 e seta real.
  As setas usavam `#i-skip` (o ícone de "pular faixa") e apareciam como ▶|;
  agora usam `#i-chevron`, inclusive nos blocos de Sistema.

**Configurações e Sistema**
- Campos, interruptores, volume e a grade de navegação usam `--s2` em vez de um
  véu translúcido de 3,5% — no escuro, os controles agora têm contorno visível.
- O hero de Sistema e de Arquivos perdeu o cartão com brilho; é texto.
- Blocos recolhíveis de Sistema: chip no ícone, seta que gira ao abrir.

## Verificação

- **410 testes OK**, incluindo `tests/test_downloads_config_211.py` (13 casos):
  cartões sem sombra/gradiente, "Mais" sem cartão duplo, chip de ícone, campos na
  superfície do tema, título legível no claro, interruptor visível, ids e destinos
  preservados e setas corretas.
- **Auditoria CDP: 12 telas × 7 resoluções → 0 problemas.**
- Conferido em 320, 390 e 768px, escuro e claro.

## O que ainda falta do prompt mestre

Etapa 04 (player em tela cheia), 08 e 09 (telas auxiliares: importar, arquivos,
overlays) e 10 (revisão final de movimento e estados de carregamento).
