# VYBE 1.4.6 — reformulação da Biblioteca e Playlists

## Interface da Biblioteca
- Aba Playlists redesenhada em lista vertical compacta, com capas quadradas, nome e contagem de músicas.
- Filtros superiores no formato de pílulas: Playlists, Favoritas e Recentes.
- Atalho visual para criar playlist, com formulário expansível e foco automático no campo de nome.
- Menu de três pontos por playlist com alterar capa, renomear e excluir.
- Mixes automáticos preservados em seção recolhível para não ocupar a tela inicial da biblioteca.

## Navegação e gerenciamento
- Adicionado botão explícito “Fechar playlist” na tela de detalhes.
- Fechar playlist limpa o detalhe, esconde os controles e retorna à lista sem sair da Biblioteca.
- Troca entre Playlists, Favoritas e Recentes agora atualiza corretamente o painel e o filtro da biblioteca.
- Ao excluir a playlist aberta, os controles e detalhes são fechados.
- Exportação CSV passa a obter o nome da playlist pelo novo layout.

## Backend
- Endpoint GET /api/playlists agora inclui `track_count` via subconsulta SQLite, sem fazer uma requisição por playlist.

## Compatibilidade
- Android mínimo mantido em API 25 (Android 7.1).
- ABI armeabi-v7a e arm64-v8a mantidas.
- versionName 1.4.6 / versionCode 11.

## Verificações
- `python -m py_compile` em bot.py e downloads.py.
- `node --check` no JavaScript embutido em painel.html.
- ZIP conferido após empacotamento.
- APK/Gradle não compilado neste ambiente; precisa ser validado no GitHub Actions.
