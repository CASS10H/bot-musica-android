# VYBE 1.5.7 — botões de pular e ficha de mídia no sistema

O áudio já tocava na 1.5.6, mas o sistema não mostrava o player (nada na saída de mídia,
sem anterior/próxima). Duas causas:

1. **A sessão nunca era registrada no serviço.** O `MediaSessionService` só adiciona a
   sessão que o `onGetSession` devolve **quando algum controlador conecta** (documentado
   no próprio Media3) — e o VYBE não usa `MediaController`, conversa com o player pela
   ponte JS. Sem sessão registrada, o `MediaNotificationManager` nunca roda: sem
   notificação, sem cartão de mídia, sem controles. Correção: `addSession(sessao)` no
   `onCreate` do serviço.
2. **Anterior/próxima somem com uma única faixa.** No fonte do
   `DefaultMediaNotificationProvider` (Media3 1.4.1), os botões vêm de
   `player.getAvailableCommands()` — e não de `isCommandAvailable()`. Com um único item na
   timeline, o ExoPlayer não anuncia `COMMAND_SEEK_TO_NEXT/PREVIOUS`, então o botão é
   omitido. Correção: `VybePlayer.getAvailableCommands()` passa a anunciar
   `SEEK_TO_NEXT/NEXT_MEDIA_ITEM/PREVIOUS/PREVIOUS_MEDIA_ITEM`, mantendo o
   encaminhamento do pedido à fila do Python.

Junto com isso: capa em `hqdefault`, álbum "VYBE", duração nos metadados, ícone da
notificação do VYBE (em vez do ícone padrão do Media3), id de sessão fixo e atualização
periódica de posição (barra de progresso na tela de bloqueio/Android Auto).

---
# VYBE 1.5.6 — correção: o áudio não tocava

A 1.5.5 trocou o `<audio>` do painel pelo ExoPlayer, mas a faixa nunca começava: ficava
em 0:00, sem erro na tela. Duas causas, ambas reproduzidas e corrigidas:

1. **401 do backend.** O `/audio/{id}` do backend exige o cookie de sessão
   (`auth(req)` → 401 sem ele) e o ExoPlayer não envia cookies, ao contrário do
   `<audio>` do WebView. Confirmado aqui: `curl` sem cookie devolve **401**, com cookie
   devolve 200. Correção: o `PlaybackService` usa um `ResolvingDataSource` que injeta o
   cookie `sessao` — lido do `CookieManager` na thread principal (`PlayerHub.cookie`) e
   aplicado só em `127.0.0.1`/`localhost`, nunca em CDN externo.
2. **Corpo comprimido sem aviso.** O backend repassava a resposta do YouTube com
   `accept-encoding` padrão do httpx e não copiava `content-encoding` para o cliente: o
   manifesto HLS chegava como lixo binário (gzip). Confirmado: os primeiros bytes eram
   `1f 8b`. Correção: o upstream é consultado com `accept-encoding: identity` e
   `content-encoding` passou a ser repassado.

Também nesta versão: falhas do player agora aparecem no painel
(`tmPlayerEstado` → toast "Não foi possível tocar: …"), falha ao iniciar o serviço é
reportada, e a ordem cookie → serviço → sonda de tipo passou a ser determinística.

---

## Base: 1.5.5 — player nativo e controle pelo sistema

Até a 1.5.4 o áudio tocava dentro do WebView (`<audio id="au">` no `painel.html`).
Isso funcionava para ouvir, mas o Android não enxergava um "player": sem notificação
de mídia com capa, sem controles na tela de bloqueio, sem botões do fone/Bluetooth e
sem Android Auto.

Na 1.5.5 o som passou a ser do **ExoPlayer (Media3)** dentro de um
`MediaSessionService`. O painel continua sendo a interface, mas agora ele manda
comandos para o player nativo em vez de tocar áudio.

## O que mudou no app

| Arquivo | Papel |
| --- | --- |
| `app/src/main/java/br/com/botmusica/app/Player.kt` | `PlayerHub` (estado compartilhado), `VybePlayer` (MediaSession), `VybeBridge` (ponte JS `window.VybePlayer`) e `Backend` (chamadas ao Python quando a tela está fechada). |
| `app/src/main/java/br/com/botmusica/app/PlaybackService.kt` | `MediaSessionService` com ExoPlayer, notificação de mídia, foco de áudio, `AudioBecomingNoisy` (pausa ao tirar o fone) e wake lock de rede. |
| `app/src/main/java/br/com/botmusica/app/MainActivity.kt` | Registra a ponte `VybePlayer` e entrega ao painel o estado do player (`window.tmPlayerEstado`). |
| `AndroidManifest.xml` | `<service .PlaybackService>` com `foregroundServiceType="mediaPlayback"`, intent-filter `androidx.media3.session.MediaSessionService` e metadado `com.google.android.gms.car.application`. |
| `res/xml/automotive_app_desc.xml` | Declara o uso de mídia no Android Auto. |
| `app/build.gradle` | `media3-exoplayer`, `media3-session`, `media3-exoplayer-hls`, `media3-exoplayer-dash` (1.4.1). Versão 1.5.5 / versionCode 19. |
| `painel.html` | Adaptador `criarPlayerNativo()`: expõe a mesma interface do `<audio>` (`src`, `play`, `pause`, `currentTime`, `volume`, `duration`, `paused`) por cima da ponte nativa. No PC/navegador nada muda: sem a ponte, volta a usar o `<audio>`. |

### Quem manda no play/pause

A fila, o "tocando/pausado" e o histórico continuam no backend Python. O player
nativo só reproduz a faixa atual. Para não criar laço de comandos:

- **Painel → player**: ordens tomadas pelo painel (ou pelo servidor) são aplicadas
  direto no ExoPlayer (`PlayerHub.doPainel`), sem voltar para o JavaScript.
- **Sistema → painel**: notificação, tela de bloqueio, fone/Bluetooth e Android Auto
  passam pelo `MediaSession`. Se o painel está vivo (ping a cada segundo), o comando
  vira `/api/pausa`, `/api/pular` ou `/api/anterior` e o painel sincroniza o player.
  Se o painel não responde (tela bloqueada, WebView parada), o próprio serviço aplica
  o comando no ExoPlayer e avisa o backend.

Próxima/anterior não usam a timeline do ExoPlayer (a fila é do Python): o
`VybePlayer` responde "há próxima/anterior" e encaminha o pedido ao servidor.

### Tipo de stream

O `/audio/{id}` do backend entrega ora arquivo progressivo (m4a/webm local ou do
CDN), ora um manifesto HLS — depende do cliente que o yt-dlp conseguiu usar. Antes de
carregar, o app faz uma sonda de 1 byte no endpoint e escolhe o tipo certo para o
ExoPlayer (`application/vnd.apple.mpegurl` → HLS, `audio/*` → progressivo). Sem isso
um `.m3u8` seria tratado como MP3 e falharia.

O resolvedor também passou a preferir stream progressivo
(`bestaudio[protocol^=http]...`): o `/audio/` proxia bytes, e um manifesto HLS traria
segmentos com URLs do CDN do YouTube, que não existem no servidor local.

## Como testar no celular

1. Instale o APK novo por cima do antigo (mesma assinatura).
2. Entre, toque uma faixa.
3. Confira: notificação de mídia com capa e botões; tela de bloqueio com controles;
   botão do fone pausa/retoma; Bluetooth mostra título/artista; barra de progresso
   da notificação move a faixa.
4. Feche o painel (app em segundo plano) e use a notificação: próxima/anterior devem
   trocar a faixa (o comando vai ao Python) e a reprodução continuar.
5. Abra o painel de novo: posição, capa e botões continuam sincronizados.

## Testes executados nesta versão

- `node --check` nos snapshots do script do painel (`panel-script-check.js`,
  `jscheck.js`) — sintaxe validada.
- Teste de contrato do adaptador em Node (13 asserções): `src` → `tocar(id, título,
  artista, duração)`, `play`/`pause`/`seek`/`volume`, estado vindo do Kotlin
  (`pos`, `dur`, `pausado`, `fim`) e os comandos `pausa`/`proximo`/`anterior` →
  endpoints `/api/pausa`, `/api/pular`, `/api/anterior`.
- Backend PC exercitado de verdade (uvicorn + navegador): painel carrega, cadastro e
  login respondem, `/api/pausa`, `/api/pular`, `/api/terminou` respondem 200 e
  `/audio/{id}` entrega fluxo de áudio.
- `assembleDebug` e `assembleRelease` (Gradle 8.9 + JDK 17 + Android SDK 35,
  Chaquopy 17 com buildPython 3.11) sem erros; lint vital do release aprovado.
- Conferência do APK gerado: classes `VybeBridge`/`PlaybackService` nos dex e o
  `painel.html` com o adaptador nativo.

Não foi possível rodar em emulador neste ambiente (sem KVM), então os itens 3–5 da
lista acima dependem do teste no aparelho.

## Limitações conhecidas

- Se o backend entregar HLS, os segmentos vêm direto do CDN do YouTube para o
  celular (o manifesto é proxado). Faixas baixadas localmente não têm essa etapa.
- O Android Auto mostra a mídia em reprodução; a navegação por listas continua no
  celular.
- A ordem "próxima/anterior" ainda depende do backend Python estar de pé.
