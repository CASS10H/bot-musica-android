# TIKMUSIC — Mixes automáticos e capas customizadas

- Adicionada coleção de mixes por estilos (Anime, Rock, Rap, Pop, Relax e Gaming).
- Mixes são montados usando faixas já presentes na biblioteca; não fazem download nem busca externa automaticamente.
- Cada mix cria uma playlist e adiciona até 50 faixas compatíveis.
- Adicionado botão Capa em cada playlist para escolher imagem local.
- Capa é redimensionada para até 420px e JPEG comprimido antes de salvar; limite de dados no frontend e backend.
- Endpoint PUT de playlists agora permite renomear e/ou atualizar cover_url sem alterar outras propriedades.
- Capa HTTPS existente continua suportada; capas data URI (JPEG/PNG/WebP) são aceitas com limite.
- JavaScript e Python foram validados sintaticamente. APK não foi compilado nem testado em dispositivo.
