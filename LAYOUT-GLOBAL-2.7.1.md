# Layout global — auditoria e correção (2.7.1)

Relatório da etapa de layout: conteúdo escondido atrás da barra inferior, cortes
horizontais, área segura contada duas vezes e rolagem dos painéis. Cada seção diz o que
foi medido, a causa e o que mudou no código.

## 1. Como foi medido

Nada foi olhado "no olho" apenas. O painel real (`painel.html` + `css/painel.css` +
`js/painel.js`) roda num harness de navegador com a API falsa:

- `.agent_tmp/audit/stubs.js` — responde `/api/*` com dados fixos (16 downloads, 10
  faixas recentes, 9 recomendações, 7 playlists, 6 filtros de busca, perfil, social).
- `.agent_tmp/audit/audit.js` — percorre as 6 abas e devolve, em JSON: altura reservada
  para a barra, elementos abaixo da linha da barra, elementos fora da tela, corte
  horizontal da página, corte no início/fim de cada carrossel, e a geometria do player
  cheio.
- `.agent_tmp/cdp.py` — dirige o Chromium por CDP com métricas de dispositivo reais.
- `.agent_tmp/matriz.py` — roda tudo em 9 tamanhos: 320x568, 360x640, 360x800, 390x844,
  412x915, 480x854, 768x1024, 844x390 e 915x412 (os dois últimos em paisagem).

Fotos de conferência em `.agent_tmp/*.png` (topo, meio e fim de cada aba).

## 2. O que estava errado

| Sintoma | Causa |
| --- | --- |
| ~62 px de conteúdo sempre atrás da barra | `main` tinha `padding-bottom:154px` fixo, enquanto barra (62) + mini player (~66) somam ~132 px; além disso a barra tinha altura declarada em 5 lugares diferentes |
| Área segura contada duas vezes | `env(safe-area-inset-*)` aparecia em ~5 regras e o `MainActivity` **também** aplicava as barras do sistema no container |
| `label.sw` (interruptor) estourando a tela | `.sw` é `inline-flex` com `width:44px` e o texto ao lado não encolhia: em 320–412 px o interruptor ficava 300–400 px fora do cartão |
| Mini player fora da tela em telas largas | `@media(min-width:600px)` centralizava com `transform:translateX(-50%)`, mas uma camada posterior reancorava `left`: o player ia para `left:-299px` em 844 px |
| Barra "flutuante" só em telas ≥900 px | `.tabs{width:min(640px…);border-radius:12px}` — barra diferente do resto do app |
| Rótulo do cabeçalho cortado em 320–360 px | `#con` com `flex:0 0 auto` e `white-space:nowrap`, sem `min-width:0` nem ellipsis |
| `main` sem padding nas laterais | cartões encostavam na borda; a margem lateral vinha de cada componente, com valores diferentes (`529px`, `18px`, `20px`, `30px` conforme a seção) |
| Carrossel sem `padding` lateral | o primeiro cartão não alinhava com o título da prateleira e o último era cortado |
| Rolagem fantasma no player cheio | `.vfp-bg` tem `transform:scale(1.04)` e `#vybe-fullplayer` não recortava |

## 3. O que mudou

### `css/painel.css` — bloco único no fim do arquivo

Uma seção final ("Estrutura de layout") passa a ser a **única fonte de verdade**:

```css
--nav-h:64px;            /* barra inferior, sem área segura */
--mini-h:66px + 8px;     /* mini player + respiro */
--barra:nav-h + inset-b; /* o que a barra ocupa de verdade */
--gutter:clamp(14px, 3.8vw, 28px);
--inset-t/b/l/r          /* 0 no APK; env() no navegador */
```

- `main` reserva `padding-bottom: calc(var(--barra) + var(--folga))` — e
  `body:not(.tem-player)` reserva só `var(--barra) + 8px`. Fim do número mágico.
- `main` recebe `padding-inline: var(--gutter)`; as seções que traziam padding próprio
  passam a usar `0`, então todo bloco alinha na mesma margem.
- `.rail` (carrossel) usa margem negativa + `padding-inline` + `scroll-padding-inline`
  iguais ao gutter: o primeiro cartão encosta na margem, o último aparece inteiro, e os
  cartões têm largura `clamp(148px, 44vw, 210px)` (antes `44%`, que encolhia a 0 dentro
  de `minmax()`).
- `.tabs` é opaca (não deixa texto passar por baixo), ocupa a largura toda em qualquer
  tela e ganhou um degradê curto acima dela para o conteúdo "sumir" em vez de ser cortado.
- `#con` com `min-width:0` + ellipsis; `label.sw` com `flex:0 0 auto` + `min-width:0` no
  texto ao lado (resolve o estouro de 300 px).
- `#vybe-fullplayer`, `#ftray`, `#psheet`, `#cat-sheet` com `overflow:hidden`
  (nada escapa e some a rolagem fantasma).
- `min-height:100vh` antes de `100dvh` (WebView antiga não conhece `dvh`).
- `@supports not (backdrop-filter: …)` deixa o cabeçalho opaco em WebView antiga.
- Telas ≥600 px: mini player continua centralizado, sem herdar `left` reancorado;
  ≥900 px: barra de navegação com largura total, igual ao celular.

### `painel.html`

A `<nav class="tabs">` saiu de dentro de `<main>` e virou irmã do conteúdo, dentro de
`#app` — é o desenho correto (barra não é conteúdo) e elimina o vazamento das regras
`main button` para os botões da barra. Nenhum seletor de JS dependia disso
(`aplicarNav()` já busca `$('.tabs')` no documento).

### `js/painel.js`

Fora do APK (navegador com `viewport-fit=cover`), `--inset-*` passam a receber `env()`.
Dentro do APK ficam em `0`, porque quem reserva as barras é o container nativo — assim o
mesmo CSS não conta a área segura duas vezes.

### `MainActivity.kt`

O conteúdo é desenhado de borda a borda em qualquer versão do Android; o container
(`FrameLayout` com o fundo do app) aplica `systemBars ∪ displayCutout ∪ ime` como
padding e o WebView recebe exatamente a área livre. `WindowInsets` antigo
(`systemWindowInset*`) cobre API < 30.

## 4. Depois da correção (medido)

| Tamanho | Conteúdo atrás da barra | Rolagem horizontal | Estouro em interruptor | Cartão cortado no fim do carrossel |
| --- | --- | --- | --- | --- |
| 320x568 | 0 | não | 0 | não |
| 360x640 | 0 | não | 0 | não |
| 360x800 | 0 | não | 0 | não |
| 390x844 | 0 | não | 0 | não |
| 412x915 | 0 | não | 0 | não |
| 480x854 | 0 | não | 0 | não |
| 768x1024 | 0 | não | 0 | não |
| 844x390 | 0 | não | 0 | não |
| 915x412 | 0 | não | 0 | não |

Reserva de espaço: `150px` com mini player (64 da barra + 70 do player + 16 de respiro),
`80px` sem mini player. Antes: `154px` fixos com `62px` de barra, o que deixava a parte
de baixo do conteúdo atrás da barra em todas as alturas.

Conferido também com o backend real (`uvicorn bot:app`, dados em `/tmp/vybe-data`): tela
de login centralizada, sem rolagem horizontal e sem erro de JS.

## 5. Limites conhecidos

- Os testes de Python (338) não cobrem CSS; a verificação de layout é o harness acima.
- Com o teclado aberto, o container nativo inclui a altura do IME, então a barra sobe
  junto com o teclado (comportamento esperado no Android, não é sobreposição).
- Em telas com altura < 380 px (paisagem muito baixa) o player cheio comprime arte e
  controles em vez de rolar; os botões continuam visíveis (medido em 844x390 e 915x412).

## 6. Entrega

- `version.json` → `2.7.1` / `code 66`.
- APK: `app/build/outputs/apk/release/VYBE-release.apk`, 47.737.188 bytes, assinado com o
  mesmo certificado da 2.7.0 (`SHA-256 738ff893…d41d0e`) — instala por cima.
- Cópia em `/workspace/public/APKs/VYBE-2.7.1.apk` e `versoes.json` com `atual = 2.7.1`
  (29 versões, sha256 conferido contra o APK).
- Conferido dentro do APK: `assets/bot-musica/css/painel.css` e `js/painel.js` são os
  arquivos corrigidos (não ficou versão velha empacotada).
- `matriz.py` final: 9 tamanhos, 0 problemas, 0 erros de JS.
- Testes Python: 338 OK.
- Pendente: `publicar.py --enviar` (o token desta sessão é de integração e leva 403 em
  `POST /releases`; precisa do PAT fine-grained do usuário).
