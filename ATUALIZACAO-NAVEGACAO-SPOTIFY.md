# Atualização TIKMUSIC — Navegação e controles

## Mudanças
- O player de música atual foi removido da coluna persistente e colocado somente na tela Início/Fila. Biblioteca, Downloads, Importar, Chat, Overlay e Config não exibem o card do player.
- Pesquisa e Descobrir músicas ficaram agrupados na tela Início junto do player.
- Navegação inferior reorganizada com Início, Biblioteca, Downloads, Importar, Chat, Overlay e Config.
- Interface da biblioteca/playlists recebeu acabamento escuro, cards e hierarquia visual mais limpa, inspirada na organização do Spotify.
- O card de ativação de áudio foi mantido na tela Início.
- A notificação do Android agora oferece ações Anterior, Play/Pause, Próxima e Parar.
- Os três controles de reprodução encaminham a ação para a MainActivity, que executa as chamadas na WebView com o cookie de sessão do app (mesmo contexto autenticado).

## Verificações
- Parser HTML executado.
- IDs HTML verificados sem duplicatas.
- Script JavaScript passou `node --check`.
- Endpoints de controle verificados no backend Python: `/api/anterior`, `/api/pausa`, `/api/pular`.
- APK não foi compilado/testado nesta atualização; precisa de ambiente Android/Gradle.
