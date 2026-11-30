# VYBE — Etapa 4: Busca e Biblioteca

## Implementado nesta etapa
- Busca com chips de categoria: Tudo, Músicas, Artistas, Playlists, Álbuns e Gêneros.
- Filtro Artistas aplica filtro por nome do artista dentro dos resultados de música retornados pelo endpoint atual.
- Categorias Playlists, Álbuns e Gêneros exibem aviso e ocultam resultados, pois o catálogo/backend atual não oferece consultas específicas para essas categorias.
- Biblioteca reorganizada com aba Playlists por padrão, e abas Favoritas, Recentes e Todas.
- Playlists e faixas ficam em áreas visuais separadas; ao escolher uma categoria de faixas, a lista correspondente aparece.
- Mantidas as ações existentes de playlists, exportação CSV, capas e controles de reprodução.

## Verificações
- JavaScript inline validado com `node --check`.
- HTML parseado; IDs duplicados não encontrados.
- ZIP testado com `unzip -t`.
- APK/Gradle não compilado nesta etapa.

## Limitação conhecida
Os filtros de Playlists/Álbuns/Gêneros na Busca são marcadores de interface com aviso; não fingem retornar conteúdo, porque o endpoint de busca existente retorna faixas.
