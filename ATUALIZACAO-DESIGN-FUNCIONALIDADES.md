# TIKMUSIC — atualização de interface e funcionalidades

## Design
- Interface principal atualizada para uma identidade escura inspirada na paleta Spotify (verde, grafite e preto), removendo o antigo destaque laranja do painel/login.
- Paletas selecionáveis: Spotify Green, Lime, Roxo e Azul.
- Refinos em cartões, pesquisa, player, navegação inferior e layout de recomendações.

## Novas funções
- Área Descobrir músicas, com sugestões baseadas nas favoritas e no histórico do usuário; fallback para faixas populares disponíveis no banco.
- Download de músicas salvo dentro do armazenamento privado do TIKMUSIC (`filesDir/bot-musica/downloads`), sem abrir o seletor de pasta externo.
- Aba Downloads com listagem, reprodução via fila e exclusão de downloads.
- Download automático opcional ao iniciar uma nova faixa; a preferência fica salva localmente.
- Configuração “Eu faço live” (sim/não). Desativada, esconde Chat, Overlay, conta TikTok, pedidos do chat e moderação. Ativada, revela as opções de live.

## Verificações
- Python: `py_compile` aprovado para app.py, bot.py e downloads.py.
- JavaScript do painel: `node --check` aprovado.
- Compilação APK: não concluída neste ambiente. O projeto não contém gradle-wrapper.jar/gradle wrapper completo e o wrapper tenta baixar Gradle, mas o acesso à rede para `services.gradle.org` não está disponível.

## Observação
A reprodução de arquivos baixados agora tenta servir o arquivo local para o mesmo ID antes de usar streaming. O backend registra os IDs baixados para que possam ser adicionados à fila.

## Complemento — Biblioteca com playlists em cards
- Reorganizada a apresentação visual das playlists em cards com capas coloridas (paletas verdes, roxas, azuis, âmbar, rosa e teal).
- Cada card destaca nome, privacidade, botão de abrir playlist e ações de renomear/excluir.
- A playlist selecionada recebe destaque visual.
- Grid responsivo com adaptações para telas pequenas.
- Mantidos os mesmos IDs de ações e endpoints existentes para abrir playlist, renomear, excluir e gerenciar faixas.
