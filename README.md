# VYBE (Android, local)

Bot de pedidos de música para lives do TikTok. Backend Python + painel HTML rodando
**inteiramente no celular** via Chaquopy. Sem VPS.

## Como gerar o APK

**Pelo GitHub Actions (este repositório):**
1. Faça push para o GitHub (branch `main`).
2. Aba **Actions** → workflow **TIKMUSIC - validar e compilar APK**.
3. Baixe o artefato **TIKMUSIC-APKs-&lt;número da execução&gt;** (APK de debug e de release).

A versão publicada para os usuários fica em **Releases** (`v1.0` em diante). O app
consulta `https://github.com/CASS10H/bot-musica-android/releases/latest/download/versoes.json`
e se atualiza sozinho quando o `code` publicado é maior que o instalado.

**Pelo Compilador Universal:** envie este conteúdo como `input/project.zip`
(o APK sai como `VYBE-release.apk`, já assinado com a chave de debug, instalável).

O backend escuta em `http://127.0.0.1:8000` (apenas localhost).
Veja `ALTERACOES.md` para o que mudou nesta versão.

## Supabase (1.2.0)
A tela Android usa a ponte nativa `TikMusicAuth` para chamar a Edge Function `register-with-invite` e o endpoint de senha do Supabase Auth. A Publishable Key está no APK (ela é pública); nunca adicione `service_role` ou segredo administrativo ao aplicativo. Tokens retornados são gravados com AES-GCM usando chave do Android Keystore.

Cadastro: nome de usuário (3–20 caracteres), e-mail, senha (mínimo 8 caracteres) e um código de convite gerado por uma conta administradora (veja "Convites únicos" no fim deste arquivo). Login: e-mail **ou** nome de usuário e senha. Após a autenticação online, o app cria/abre a sessão SQLite local e sincroniza perfil, ajustes, favoritos, playlists, faixas e histórico com o Supabase; o SQLite continua sendo o cache local que mantém o player funcionando sem rede.


## Atualização 1.4.1 — mixes automáticos e capas de playlists

- Mixes locais por estilos (Anime, Rock, Rap, Pop, Relax e Gaming), usando faixas da biblioteca atual.
- Escolha de capa por imagem local; imagem é reduzida e comprimida no painel antes de ser enviada ao backend.
- Endpoint de playlist permite editar nome e capa de forma independente.
- Capas de imagem podem ser sincronizadas via campo cover_url do Supabase.
- APK não foi compilado nesta atualização.


## Marca e autoria

VYBE — desenvolvido por Cássio Henrique. © 2026 para elementos originais do projeto. Conteúdo de terceiros permanece sob direitos/licenças dos titulares.

### Navegacao revisada
Barra inferior com Inicio, Buscar, Biblioteca, Downloads e Mais. Importar, Chat, Overlay e Config ficam organizados em Mais. A pesquisa tem pagina dedicada. O player em Inicio usa capa compacta (max 200px) e os cards de resumo/atividade ficam ocultos para reduzir excesso de rolagem. Botões e navegação são fluidos para telas Android pequenas.

## VYBE 1.4.5 — downloads internos

A versão 1.4.5 reforça o download no próprio aplicativo: yt-dlp fixado em versão compatível com Python 3.11, uma transferência simultânea no Android, novas tentativas em falhas temporárias, verificação de arquivo e prevenção de duplicatas. Os arquivos finais ficam no armazenamento privado do VYBE. Consulte `CORRECOES-VYBE-1.4.5.md` para o fluxo e as limitações de teste.

## VYBE 1.4.6 — Biblioteca e Playlists
A Biblioteca recebeu uma apresentação em lista, inspirada na referência enviada: capas quadradas, título, total de músicas, filtros em pílulas e menu de opções. A tela de detalhes agora possui ação explícita para fechar a playlist e voltar à coleção. Favoritas e Recentes também alternam corretamente para a lista de faixas. Mixes automáticos foram preservados em seção recolhível.

## Integração SpotDL (etapa 2)

O projeto inclui `spotdl_service/`, um serviço auxiliar isolado em Python 3.13.
Ele identifica faixas Spotify, devolve metadados e baixa o áudio; o app
Chaquopy/Python 3.11 conversa com ele pelo módulo `spotdl_bridge.py`. Para
habilitar identificação e download, configure `SPOTDL_SERVICE_URL` e
`SPOTDL_SERVICE_TOKEN` no ambiente do servidor VYBE. O token nunca deve ser enviado ao painel web.

O serviço também baixa áudio: `POST /v1/download` executa `spotdl download` e
devolve o arquivo gerado. No app, o download manual (botão **Baixar áudio
(SpotDL)** na área do Spotify) e o download automático (preferência *Usar o SpotDL
nesses downloads*) passam pelo mesmo `GerenciadorDownloads`, com fila, status,
cancelamento e deduplicação já existentes. Sem o serviço configurado, tudo continua
funcionando pelo `yt-dlp` e pelo catálogo do Wikimedia Commons.
## Cadeia de fallback do download automático

O download automático tenta, nesta ordem: (1) o vídeo que está tocando, com
quatro estratégias de extração do `yt-dlp`; (2) se o vídeo falhar (removido,
bloqueado, região), busca a faixa pelo nome `artista + título` (`ytsearch1`) e
baixa o primeiro resultado; (3) se a busca também falhar e o serviço SpotDL
estiver configurado, tenta o SpotDL com o mesmo nome. O estado do job informa o
que aconteceu (`via_busca` e o texto "áudio obtido pela busca por nome").

## Download do Spotify sem serviço externo

O app resolve links do Spotify sozinho: consulta a página de embed/oEmbed do
Spotify (sem credenciais) para obter título, artista e duração, busca a faixa no
YouTube (`ytsearch`) e baixa pelo `yt-dlp` embutido. É o mesmo caminho do
`GerenciadorDownloads`, com fila, progresso e cancelamento. O casamento é por
semelhança de título/artista e proximidade de duração, então pode errar em
remix/cover/ao vivo. O arquivo sai em `m4a`, sem `ffmpeg`.

O serviço SpotDL continua opcional: se estiver configurado, ele tem preferência;
sem ele, esse caminho interno é usado automaticamente.

## Como ligar o SpotDL no app (passo a passo)

1. Publique `spotdl_service/` (Docker + HTTPS) com `SPOTDL_SERVICE_TOKEN`,
   `SPOTIFY_CLIENT_ID` e `SPOTIFY_CLIENT_SECRET`. Teste com
   `curl -H "Authorization: Bearer $TOKEN" https://SEU-HOST/health`.
2. Aponte o app para esse serviço. Duas formas: variáveis de ambiente
   `SPOTDL_SERVICE_URL`/`SPOTDL_SERVICE_TOKEN`, ou um arquivo `spotdl.json`
   (`{"url": "https://SEU-HOST", "token": "..."}`) na pasta de dados do bot —
   no Android é o diretório retornado por `getFilesDir()`, e dá para enviar com
   `adb push spotdl.json /sdcard/Android/data/br.com.botmusica.app/files/`
   (ajuste o caminho conforme o aparelho). Sem essa configuração o app continua
   funcionando só com yt-dlp e Wikimedia Commons, e o botão do SpotDL responde
   "serviço não configurado".
3. Compile o APK. O `spotdl_service/` não entra no APK: o SpotDL exige Python
   3.13 e dependências nativas que não cabem no Chaquopy/Python 3.11.

## Desenvolvimento SpotDL

Consulte `ETAPA2-SPOTDL-METADADOS.md` e `ETAPA3-INTERFACE-SPOTDL.md` para o histórico da identificação. Identificação e download estão conectados à interface quando o serviço auxiliar estiver configurado (`SPOTDL_SERVICE_URL` e `SPOTDL_SERVICE_TOKEN`). O SpotDL usa YouTube como fonte de áudio; baixar gravações protegidas pode violar direitos autorais e os termos do YouTube/Spotify, e a responsabilidade pelo uso é de quem opera o serviço.


## VYBE 1.5.4 — Spotify e áudio licenciado

O download pode vir de duas fontes. Com `spotdl_service/` configurado, o SpotDL
resolve a faixa e transfere o áudio. Sem ele, o app consulta o Wikimedia Commons e
só aceita arquivos com metadados inequívocos CC0, CC BY ou CC BY-SA e autoria
presente; a licença é revalidada antes da transferência e o usuário confere a
página do arquivo. Não há validação de domínio/host do arquivo baixado: qualquer
URL devolvida pelo catálogo é aceita. A atribuição e os links de origem/licença
são guardados junto aos metadados offline quando existem.

Jamendo foi avaliado e descartado para downloads offline: a cláusula 3.3 dos seus
Termos de API restringe apps desenhados para cache/acesso offline.

Consulte `ETAPA4-PROVEDOR-LICENCIADO.md` e `ETAPA5-TESTES-FINAIS.md` para critérios,
testes e limitações. A disponibilidade real de faixas depende do catálogo Commons;
não há garantia de encontrar a gravação correspondente à faixa Spotify.


## Atualização 1.5.5 — player nativo (MediaSession)

O áudio saiu do WebView e passou a tocar no ExoPlayer (Media3) dentro de um
`MediaSessionService`. Isso habilita notificação de mídia com capa e botões, controles
na tela de bloqueio, botões do fone/Bluetooth e Android Auto. O painel fala com o
player pela ponte `window.VybePlayer`; o backend Python continua dono da fila.
A 1.5.6 corrige o áudio que não iniciava: o `/audio/{id}` exige cookie de sessão (o
ExoPlayer não enviava) e o backend repassava o manifesto HLS comprimido sem o header de
codificação. A 1.5.7 registra a sessão no serviço (`addSession`) e anuncia anterior/próxima em
`getAvailableCommands()`, para o player aparecer na saída de mídia do sistema com os
botões de pular. Detalhes, testes e limitações em `ATUALIZACAO-PLAYER-NATIVO-1.5.5.md`.

## Atualização 1.5.8 — redesign do painel (sistema de design)

O painel (`assets/bot-musica/painel.html`) foi reescrito sobre um sistema de design
próprio, escuro e compacto, com cabeçalho fixo, navegação inferior flutuante e player
em duas camadas (mini player acima da navegação e player cheio com capa grande).

- **Início:** saudação, mosaico de atalhos (`#home-tiles`), prateleiras horizontais de
  recomendações, tocadas recentemente, playlists e álbuns (`#shelf-recentes`).
- **Buscar:** título visível, campo com botão verde, filtros por tipo e sugestão inicial.
- **Biblioteca:** playlists em lista compacta com capa, menu e criação; mixes
  automáticos em cartões com ícone colorido; tabela de faixas com favoritar.
- **Downloads:** resumo de faixas/tamanho, "Atualizar", "Apagar todos" (com confirmação
  em dois toques), alternador de modo offline e lista paginada de 12 em 12
  ("Mostrar mais"), com licença e link de origem embutidos na linha.
- **Mais/Configurações:** seções leves (sem cartões pesados), interruptores no estilo
  do sistema, volume e paleta na própria tela, resumo de atividade.

Backend: novo `DELETE /api/downloads` em `bot.py` — remove todos os metadados e os
arquivos baixados, devolvendo `{"ok": true, "apagados": N}`.

Build: se o Python 3.11 não for o padrão da máquina, aponte o interpretador de build com
`VYBE_BUILD_PYTHON=/caminho/para/python3.11 ./gradlew assembleRelease` (o `app/build.gradle`
lê essa variável e só a aplica quando definida).


## Atualização 1.5.9 — tela da playlist e controles de reprodução

A playlist deixou de abrir numa bandeja dentro da Biblioteca: agora ela tem tela
própria (`#tab-pl`, rota `#pl`), no estilo do Spotify.

- **Capa e cabeçalho:** capa grande (136 px, paleta da playlist ou imagem enviada),
  nome em destaque, contagem de músicas e duração total.
- **Ações:** botão de play verde que vira pausa quando a playlist está tocando,
  aleatório, repetir em ciclo (desligado → playlist → esta música, com ícone e ponto
  verde), baixar playlist e menu (`⋮`) com adicionar músicas, alterar capa, renomear,
  exportar CSV e excluir.
- **Faixas:** lista com número, capa, título, artista, duração (quando existir) e botão
  de remover; a faixa em reprodução fica verde e a linha ganha destaque.
- **Voltar** (botão e botão físico do Android) retorna à Biblioteca; o modo
  "Adicionar músicas" continua na Biblioteca e o "Voltar" dele retorna à playlist.
- **Renomear** usa formulário na própria tela (`#pl_rename_form`): `prompt()` não
  existe no WebView do Android e o item do menu não fazia nada no app.
- **Sincronização opcional:** falha em `/api/supabase/sync` (token expirado, offline)
  não abre mais a tela de login no meio de uma ação; `api()` aceita `{silencioso:true}`
  e `sincronizar()` centraliza essas chamadas.


## Atualização 1.7.3 — ícone no tamanho dos vizinhos

O ícone ainda parecia grande porque o launcher mostra só **72 dos 108dp** do ícone
adaptativo: um glifo com 55% do canvas virava **82% da área visível**. Agora:

- adaptativo e temático: glifo com **40% do canvas** = 60% do que aparece na tela;
- redondo: **55%** do diâmetro;
- comum (arte inteira): 62,5%, igual à arte.

versionName 1.7.3, versionCode 37.

## Atualização 1.7.2 — ícone sem zoom, nome editável e TikTokLive de volta

Três correções que saíram juntas:

- **Ícone sem zoom.** O ícone comum era o cartão da arte recortado e esticado até a borda,
  o que deixava o "V" com **81,8%** da largura — parecia ampliado. Agora o ícone comum é a
  **arte inteira** apenas reduzida, e o glifo fica nos **62,5%** do original. No redondo o
  glifo passou de 66% para **60%**, e no adaptativo de 62% para **55%** da área de 108dp
  (folga maior em máscara circular).
- **Nome de exibição editável.** `perfil.py` normaliza o nome (minúsculo, sem espaço, com
  acento dobrado: "João" → `joao`, até 20 caracteres) e `POST /api/perfil/nome` grava com
  bloqueio de nome repetido (409). O campo fica em **Configurações → Conta**, e o nome é
  espelhado no Supabase para valer também num aparelho novo.
- **TikTokLive funcionando de novo.** O APK empacotava `pyee 13.0.1`, que removeu
  `pyee.base.Handler` — o import do TikTokLive quebrava e o chat da live ficava inativo.
  `pyee==11.1.0` está fixado em `requirements.txt` e em `pc/requirements-pc.txt`.
- `pc/iniciar-vybe.bat` passou a instalar `pc/requirements-pc.txt` (o `requirements.txt`
  compartilhado tem `vendor/protobuf3-to-dict`, que só o Chaquopy resolve).
- versionName 1.7.2, versionCode 36. 97 testes em `app/src/main/python/tests`.

## Atualização 1.7.1 — nova capa do app

A capa agora é a **sua arte**, sem redesenho: `tools/icone-vybe.png` (1254x1254, "V"
verde-água com a ponta do laço dobrada sobre fundo preto) é a única fonte, e
`tools/gerar-icone.py` deriva tudo dela.

- **Ícone normal** (Até Android 7.1, e em alguns launchers): o cartão da arte recortado e
  arredondado — mesmo desenho do arquivo, sem o contorno cinza da moldura de apresentação.
- **Ícone redondo**: o glifo recortado sobre um círculo preto.
- **Ícone adaptativo** (Android 8+): fundo `#000000` + glifo dentro da área segura de
  108dp, então não corta em máscara nenhuma (círculo, squircle, gota).
- **Ícone temático** (Android 13+): silhueta branca do "V", que aparece na cor do sistema.
- **Capa** (`assets/vybe-cover.png`): a arte original, intacta.
- Recorte do glifo: o fundo preto sai pelo domínio do verde (verde menos vermelho), então
  a sombra escura do laço continua opaca e as bordas ficam suaves — nada de franja preta.
- **Trocar a arte depois:** substitua `tools/icone-vybe.png` e rode
  `python3 tools/gerar-icone.py` (precisa de Pillow). `python3 tools/gerar-icone.py
  preview` gera só uma conferência em /tmp.
- versionName 1.7.1, versionCode 35.

## Atualização 1.6.9 — descobertas fora da biblioteca

Até a 1.6.7 tudo que o VYBE sugeria vinha do que você já tinha. Agora tem uma seção
**Descobertas**, com músicas que ainda não estão na sua biblioteca:

- **De onde vêm**: pega os 3 artistas que mais pesam na sua escuta, busca o catálogo
  deles no Deezer e, para cada um, também os **artistas parecidos** (Justice, Kavinsky,
  Gesaffelstein ao redor de Daft Punk, por exemplo).
- **Como escolhe**: afinidade pelo artista, força do vínculo (artista seu = 1,0;
  artista parecido = 0,45 a 1,0 conforme o quanto você ouve a semente), novidade
  (artista que você não tem vale mais), popularidade e **saturação** (artista que já
  ocupa sua biblioteca rende menos).
- **Filtros**: nada que você já tem, nada que você pulou nos últimos 45 dias, no máximo
  2 faixas por artista.
- **Cada cartão diz o porquê**: "Mais de Daft Punk", "Porque você ouve Daft Punk",
  "Novo: Gesaffelstein".
- **"+":** resolve o vídeo no YouTube, põe na fila e já baixa — e a faixa entra na sua
  biblioteca (então some das descobertas e passa a valer para as recomendações).
- **Sem internet ou modo offline**: a seção não faz nada (aparece o aviso), para não
  gastar dados à toa.
- O que já foi resolvido fica em cache por 2 horas; o botão **Outras** força uma nova
  leva.
- versionName 1.6.9, versionCode 33.

## Atualização 1.6.7 — recomendação de verdade

Antes a seção **Feito para você** era só "favoritas, depois mais tocadas, depois mais
recentes". Agora existe um recomendador de verdade, que aprende com o uso:

- **Sinais que ele ouve**: cada música que toca, cada uma que chega ao fim, cada pulo
  (pular no começo pesa mais que pular no fim), cada coração, cada pedido no chat.
  Tudo guardado na tabela `eventos`.
- **Memória com prazo**: o que você ouviu ontem vale mais que o que ouviu no mês
  passado — cada sinal perde metade do peso a cada 21 dias.
- **Ranking**: 45% afinidade sua pela faixa + 20% parecido com o que acabou de tocar
  (mesmo artista, título, playlist em comum, mesma sessão de escuta) + 15% força do
  artista + 10% o que a casa toda ouve + 10% novidade.
- **Sem repetição chata**: o que tocou nos últimos 90 minutos não volta; no máximo 2
  faixas do mesmo artista na lista; o que está na fila e o que está tocando ficam fora.
- **Cada sugestão explica o motivo** no cartão: "Favorita sua", "Parecido com One More
  Time", "Mais de Daft Punk", "Você ouve sempre", "Popular no VYBE", "Nova para você".
- **O autoplay usa o mesmo cérebro**: a próxima música do modo automático é o topo do
  ranking (o sorteio antigo virou só reserva para biblioteca minúscula).
- versionName 1.6.7, versionCode 31.

## Atualização 1.6.6 — a fila da tela inicial também abre na bandeja

- A seção **Fila de reprodução** da tela inicial não despeja mais a fila inteira: mostra os
  **3 próximos** (com os mesmos chips de baixar e favoritar) e um botão
  **Abrir a fila (12)**.
- Esse botão abre a **mesma bandeja** do player: contagem, **Embaralhar**, tocar a seguir,
  remover e a lista completa.
- Aberta pela tela inicial, a bandeja esconde o rodapé "Ir para a fila na tela inicial"
  (você já está nela); aberta de outra aba ou de cima do player, o rodapé aparece.
- **Aleatório** e **Limpar** continuam no cabeçalho da seção, como antes.
- versionName 1.6.6, versionCode 30.

## Atualização 1.6.5 — a fila não para mais quando a tela apaga

- **Corrigido:** ao terminar uma música com o app em segundo plano (tela apagada ou outro
  app na frente), a próxima às vezes não começava — voltava só quando você abria o VYBE.
  Agora quem carrega a faixa é o **serviço de reprodução**, não o painel: ele pergunta ao
  backend qual é a música atual e carrega sozinho, com a interface fechada ou não.
- **Corrigido:** o **pular/voltar da notificação** também dependia do painel estar rodando.
  Agora o serviço aplica o comando, o backend troca a faixa e o áudio já muda na hora, com
  o app fechado.
- Nada muda no uso com o app aberto: o painel continua no comando e o serviço só assume
  quando o painel para de responder (sem ping).
- Ao voltar para o app, a música **não reinicia** mais do zero: o painel reconhece que a
  faixa já está carregada (mesmo `seq`) e só atualiza a tela.
- versionName 1.6.5, versionCode 29.

## Atualização 1.6.4 — a fila abre numa bandeja

- O botão **Fila de reprodução** (no player cheio e no mini player) agora abre uma
  **bandeja** que sobe por cima da tela, em vez de mandar você para a aba Início com a
  lista inteira. O player continua atrás, tocando.
- A bandeja mostra a fila em linhas curtas (número, capa, título, artista e duração),
  com a contagem no topo ("12 músicas na fila"). Tocar numa linha manda a música para
  tocar a seguir; o X remove; **Embaralhar** mistura a fila.
- **Ver tudo na tela inicial** abre a aba com a versão completa (chips de download,
  quem pediu, favoritar).
- Fecha pelo X, tocando no fundo escuro ou com o botão físico do Android.
- A bandeja só se redesenha quando a fila muda de verdade, então rolar a lista não
  "pula" a cada segundo.
- versionName 1.6.4, versionCode 28.

## Atualização 1.6.3 — busca por álbum, playlist, artista e gênero

- **Os filtros da aba Buscar agora funcionam de verdade.** Além de "Tudo" e "Músicas"
  (YouTube, como antes), as opções **Álbuns**, **Playlists**, **Artistas** e **Gêneros**
  consultam o catálogo público do Deezer — sem chave, sem login, sem serviço pago.
- **Ficha do item:** tocar num álbum/playlist/artista/gênero abre uma ficha com capa,
  nome, dono/ano, quantidade de faixas e a lista completa (com duração). Cada linha tem
  botão de tocar; no topo, **Tocar tudo** (substitui a fila e já começa) e
  **Adicionar à fila** (soma sem mexer no que está tocando).
- **Como a música chega ao player:** o catálogo só fornece metadados; cada faixa é
  resolvida no YouTube (4 buscas em paralelo, ~2 s para 10 faixas) na hora de tocar.
  O que não for encontrado é ignorado, e o app informa quantas entraram.
- **Gêneros:** os 27 gêneros do Deezer aparecem em grade com capa; dentro do gênero, a
  lista vem do ranking do próprio gênero. Buscar por texto filtra os gêneros (sem acento,
  então "reggae" acha "Reggae").
- **Botão físico do Android** fecha a ficha do catálogo em vez de sair do app.
- versionName 1.6.3, versionCode 27.

## Atualização 1.6.2 — player com a cor da capa e ajustes na aba Mais

- **Fundo da tela de reprodução com as cores da capa:** a arte é reduzida a 26×26 px num
  canvas, os pixels são agrupados por faixa de matiz (ignorando branco, preto e cinza) e a
  faixa de maior peso vira o tom do fundo, escurecido para o texto branco continuar legível
  (luminosidade fixa em 31% e 13%). Duas camadas se alternam com fade de 0,55 s para a
  troca entre faixas não piscar.
- **Sem CORS, sem travar:** as miniaturas vêm de `i.ytimg.com` com `Access-Control-Allow-Origin: *`,
  então o canvas não fica "sujo". Se a imagem falhar (CORS, offline, capa ausente), o tom é
  derivado de um hash do id da música — cada faixa continua com uma cor estável e própria.
- **Cache por faixa:** até 80 paletas ficam em memória; voltar para uma música anterior não
  recalcula nada.
- **Aba Mais enxuta:** a seção "Sua atividade" (resumo de reproduções, mais tocadas, quem mais
  pediu, pedidos recentes e o painel de log) saiu da interface, junto com `loadStats()` e o
  CSS que só ela usava.
- versionName 1.6.2, versionCode 26.

## Atualização 1.6.1 — identidade visual minimalista

A capa/ícone do app deixou de ser o "V" neon (glow, anel, equalizador, gradientes) e virou
um "V" geométrico chapado, uma cor só, sobre grafite esverdeado.

- **Marca:** traço único com pontas arredondadas e junta curva no ápice; cor `#34D399`.
- **Fundo:** `#0C1210` (mesmo tom do fundo do app, antes um roxo `#12081C` que não combinava).
- **Tamanhos:** `mipmap-*/ic_launcher.png` (48dp, cantos de 22%), `ic_launcher_round.png`
  (círculo) e `ic_launcher_foreground.png` (108dp, dentro da zona segura de 72dp do ícone
  adaptativo — nada é cortado em máscara redonda ou squircle).
- **Ícone temático (Android 13+):** camada `<monochrome>` nova, então o ícone acompanha o
  tema do sistema (claro/escuro, Material You).
- **Capa 1254×1254:** `assets/vybe-cover.png` regerada com a mesma marca.
- **Reprodutível:** `python tools/gerar-icone.py` (Pillow) regenera tudo; mude `FUNDO`/`MARCA`
  no topo do arquivo para outros tons.

## Atualização 1.6.0 — cofre dos áudios e convites de uso único

### 1. Cofre: só o VYBE reproduz o que baixou

Todo download interno passa a ser gravado **cifrado**: AES-256/CTR com chave criada no
Android Keystore (alias `vybe_cofre_v1`). A chave nunca sai do Keystore — ela é presa ao
aparelho e ao app —, então copiar o arquivo para fora (gerenciador de arquivos, backup,
`adb pull`, outro aparelho) entrega ruído.

- **Sem cópia em claro:** o áudio é cifrado durante a própria transferência
  (`MusicVault.abrirEscrita`), não depois. O arquivo fica `…mp3.enc` na pasta privada do app.
- **Reprodução normal:** `/audio/{id}` no backend decifra enquanto envia
  (`app/src/main/python/cofre.py`), com suporte a `Range`/`206` — busca, retomada e o player
  nativo continuam funcionando. `HEAD` responde só cabeçalhos.
- **Como o seek é possível:** o IV é `nonce(8 bytes aleatórios) || contador(8 bytes)`, então
  ler a partir do byte N é só somar o bloco ao contador do IV. Nada é decifrado até o fim.
- **Arquivos antigos:** ao abrir o app, `cofre.migrar()` cifra os downloads que ficaram em
  claro em versões anteriores.
- **Rede de segurança:** se o Keystore falhar no aparelho, o download continua em claro (como
  antes) em vez de virar um arquivo ilegível; a tela Configurações → Armazenamento mostra
  "Proteção dos áudios: N download(s) cifrado(s)…" (`/api/cofre`).
- **Servidor de PC:** não tem Keystore, então não cifra; um arquivo cifrado vindo do celular
  responde `409` no PC.

### 2. Convites únicos gerados por você

O código fixo (`HENRI`) saiu do aplicativo. Quem libera acesso agora é a tabela `convites`
do Supabase, e cada código vale **um único cadastro**.

- **Gerar:** Configurações → **Convites de acesso** (a tela só aparece para conta
  administradora). Escolha a validade (7 dias, 30 dias ou sem expiração) e toque em
  **Gerar convite** (o código já vai para a área de transferência) ou **Gerar 5**.
- **Enviar:** cole no chat/WhatsApp. Formato `ABCD-EFGH` — 8 caracteres de 40 bits, sem
  letras ambíguas (I, O, 0, 1).
- **Usar:** a pessoa informa o código em "Código de convite" ao criar a conta.
- **Depois de usado:** o código aparece riscado com data e hora do cadastro e não pode ser
  reaproveitado; a Edge Function consome o código com `UPDATE … WHERE usado_em IS NULL`
  (atômico) antes de criar o usuário, e devolve o convite se a criação falhar.
- **Passo a passo de instalação (celular ou PC):** `supabase/LEIA-ME.md`.
- **Instalação obrigatória no Supabase** (só precisa fazer uma vez):
  1. SQL Editor → rodar `supabase/convites.sql` (tabela + três políticas de RLS; sem
     funções PL/pgSQL — o consumo do código é um `UPDATE` atômico feito pela Edge Function).
  2. Marcar sua conta como administradora (instrução no fim do mesmo arquivo).
  3. Publicar a função: `supabase functions deploy register-with-invite --project-ref fpqzxqkgkpkbykfceihb`
     usando o código de `supabase/functions/register-with-invite/index.ts`.
  4. Sair e entrar de novo no app para o token trazer o papel de admin.

  Sem os passos 1–3 o cadastro responde "código de convite inválido/utilizado", porque quem
  valida o código é o servidor (o app nunca guarda uma lista de códigos válidos).

## 2.1.0 — biblioteca organizável e bot mais completo

- **Editar metadados:** cada faixa da playlist ganhou o botão de lápis. Título e artista
  são corrigidos em `faixas` e nas playlists da conta (`PATCH /api/faixas/{vid}`); a
  biblioteca e o Supabase seguem o novo texto na próxima sincronização.
- **Duplicados:** "Remover duplicados" no menu da playlist apaga as repetições mantendo a
  primeira ocorrência. A comparação ignora acento, caixa e pontuação (`Café com Leite` e
  `cafe com leite` são a mesma música) e registra cada remoção para o sync
  (`POST /api/playlists/{id}/duplicados/remover`).
- **Exportar M3U:** o menu agora exporta a playlist como `.m3u8` com `#EXTM3U`,
  `#EXTINF:<segundos>,<artista> - <título>` e a origem de cada faixa (`source_url`, ou
  `vybe:<id>` quando a música só existe no catálogo). A importação de M3U continua igual.
- **Bot da live:** `!help` (lista curta, com os comandos de moderador só para quem modera),
  `!pular` como atalho de `!skip`, `!favorita` (marca a faixa atual na biblioteca),
  espera de 10 s entre pedidos por pessoa (`cooldown_pedido`, moderador não espera) e
  `!banir @usuário` / `!liberar @usuário` (lista `banidos`, quem está nela não pede música).
- **Presente no topo:** quem manda presente tem o pedido que já estava na fila movido para
  o começo (`prioridade_presente`, ligado por padrão).
- **Release:** o job de testes do CI instala as dependências a partir de `app/`, onde
  `vendor/protobuf3-to-dict` existe; antes o `pip install` rodava na raiz e o job falhava.
- versionName 2.1.0, versionCode 52.

## 2.2.0 — conta sob controle, gostos explícitos e rádio

- **Meus dados (LGPD):** em Configurações → Meus dados, "Baixar meus dados" gera um JSON
  com conta, ajustes, playlists, favoritas, histórico de escuta e uso de espaço
  (`GET /api/conta/dados`). "Excluir conta" pede confirmação em dois toques: o app devolve
  um código de 6 dígitos válido por 10 minutos e só apaga depois que ele é digitado
  (`POST /api/conta/exclusao/pedir` + `DELETE /api/conta/exclusao`). A exclusão remove
  biblioteca, playlists, favoritas, sinais, histórico, backups e downloads daquela conta e,
  com a Edge Function `delete-account` publicada, também o usuário no Supabase.
- **Gostei/não gostei:** o cartão da biblioteca ganhou o botão de "não gostei"
  (`POST /api/faixas/{vid}/feedback`), que grava `desfavor` no recomendador — a música
  perde espaço nas sugestões sem sair da biblioteca. O coração continua sendo o `favor`.
- **Rádio do artista:** o botão de disco no cartão monta uma fila a partir do artista
  (`GET /api/radio`): primeiro o que já está na biblioteca, do mais ouvido para o menos,
  depois o que o ranking híbrido sugere. O que já está na fila não entra de novo.
- **Top artistas e músicas:** o cartão "Tempo de escuta" passou a somar 30 dias e mostra os
  cinco artistas e as cinco músicas mais ouvidas (`GET /api/stats/resumo`).
- **Nuvem:** `supabase/functions/delete-account/index.ts` é a função que apaga a conta no
  Supabase a partir do JWT do próprio usuário; `supabase/LEIA-ME.md` explica o deploy e a
  checagem das chaves `on delete cascade`.
- versionName 2.2.0, versionCode 53.

## 2.3.0 — a mesma conta em dois aparelhos

- **Fila entre aparelhos:** ao sincronizar, a fila vai junto no JSON de ajustes da conta
  (`fila_dispositivos`, com data). Quem tocou por último manda; o outro aparelho adota a
  fila e ignora o que já saiu da biblioteca. Nada de tabela nova: continua valendo o RLS
  de `user_settings`.
- **Controle remoto:** Configurações → Sistema → "Outro aparelho" manda Tocar, Pausar,
  Anterior e Pular para quem estiver tocando (`POST /api/remoto`). No aparelho que deve
  obedecer, marque "Receber comandos neste aparelho": ele consulta a cada 5 s
  (`GET /api/remoto`), executa o comando uma única vez e marca como executado — o aparelho
  que enviou o comando nunca o executa.
- **Contas e uso (admin):** novo cartão com playlists, escutas e aparelhos de cada conta,
  visível só para quem tem `app_metadata.role = "admin"`. Sem as políticas de leitura da
  seção 4 de `supabase/LEIA-ME.md`, o cartão mostra apenas a sua conta e explica o motivo.
- versionName 2.3.0, versionCode 54.

## 2.4.0 — sem internet continua funcionando

- **Busca que não morre:** se a busca remota falhar, o backend responde com a sua
  biblioteca (`POST /api/buscar`) e a tela avisa "Sem internet: mostrando o que já está na
  sua coleção". `{"local": 1}` força esse modo.
- **Cartão "Conexão e pendências"** (Sistema): mostra favoritos, playlists e faixas de
  playlist esperando envio, quantas músicas estão no aparelho e se a conta está conectada,
  com o botão "Sincronizar agora".
- **Aviso de conexão** fixo no topo quando o aparelho fica sem rede, e sincronização
  automática 1,5 s depois de a conexão voltar.
- **Acessibilidade:** campos de busca, nome de playlist, capa e backup ganharam rótulo
  acessível; novo teste garante que todo botão e todo campo continuem rotulados e que os
  avisos usem `aria-live`.
- **Migração testada:** banco da 2.0 subindo para a atual sem perder a fila salva, e banco
  de versão futura não é rebaixado.
- versionName 2.4.0, versionCode 55.
