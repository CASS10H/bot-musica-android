# VYBE 2.10.0 — Início, busca e biblioteca na mesma linguagem do Social

Depois do Social (2.9.0), faltava o resto do caminho: as telas principais tinham
sido agrupadas na 2.6, mas cada bloco virou um cartão com gradiente e sombra. O
resultado era um app com duas gramáticas visuais — Social chapado e minimalista,
Início/Busca/Biblioteca com cartões flutuantes.

Esta entrega achata as três telas. Não é troca de cor: é a mesma decisão de
linguagem do bloco 5.0, aplicada onde ainda faltava.

## O que mudou

**Início**
- A saudação deixou de ser um cartão com brilho verde e virou texto: "VYBE",
  "Boa noite", "O que você quer ouvir hoje?". O `#home-greet` continua sendo
  escrito pelo JS; o subtítulo é fixo.
- Atalhos: superfície `--s2`, borda de 1px, raio 12, 66px de altura. Título com
  duas linhas antes do corte, para não virar "Playlist de…".
- Prateleiras: cartão `--s1` com borda, capa sem sombra, hover só trocando de
  superfície. Sem `translateY` e sem sombra em camadas.
- Cabeçalhos de seção com 17px/700 e ação discreta ("Atualizar", "Mostrar tudo")
  em vez de caixa com contorno.

**Busca**
- O bloco deixou de ser um cartão dentro da página: sem borda, sem padding, sem
  sombra. O campo virou pílula de 48px e o botão é preenchido com o acento.
- Os seis filtros (Tudo, Músicas, Artistas, Playlists, Álbuns, Gêneros) viraram
  blocos de categoria em grade — dois por linha no celular, mais no tablet. O
  ativo fica preenchido com o acento.
- As três dicas de uso continuam na tela, agora como linhas com borda.

**Biblioteca**
- O seletor Playlists/Favoritas/Recentes virou trilho segmentado, igual ao do
  Social: fundo `--s2`, pílula preenchida no ativo.
- Os filtros inteligentes (Mais tocadas, Esquecidas, Nunca tocadas, Baixadas)
  quebram linha em vez de rolar para fora da tela — antes "Baixadas" ficava
  escondido.
- "Criar playlist" é um bloco tracejado com o + no acento; o botão redondo de
  criar usa o acento chapado; os cartões de mix perdem gradiente e sombra.

## Nada de estrutura nova

Os ganchos continuam os mesmos: `data-tab`, `data-f`, `data-library-view`,
`data-plsel`, `data-search-filter`, `data-plcreate-open`, `data-mix`. Nenhuma
função de `painel.js` foi alterada — o único arquivo de marcação tocado foi
`painel.html`, com uma linha de subtítulo na home.

## Verificação

- **397 testes OK**, incluindo `tests/test_inicio_busca_biblioteca_210.py`
  (17 casos): ausência de gradiente/sombra nos cartões, home e busca sem cartão,
  filtros em grade, filtro ativo no acento, chips que quebram linha, ganchos
  preservados e modo claro sem cartão branco.
- **Auditoria CDP: 12 telas × 7 resoluções → 0 problemas.** A auditoria agora
  cobre Início, Busca, Biblioteca, Downloads e Mais, e passou a ignorar o
  transbordo proposital dos carrosséis horizontais.
- Conferido em 320, 390 e 768px, no escuro e no claro.

## O que ainda falta do prompt mestre

Etapas 04 (player), 05 (downloads), 07 (configurações), 08 e 09 (telas
auxiliares) e 10 (revisão final). Downloads e Configurações continuam com o
agrupamento da 2.6, com gradiente e sombra — é o próximo bloco a achatar.
