# VYBE 1.4.4 — correções de inicialização, notificações e downloads

- Android mínimo API 25 (Android 7.1).
- Chaquopy/Python 3.11 e ABIs armeabi-v7a + arm64-v8a (32 e 64 bits).
- yt-dlp carregado sob demanda: falhas do módulo de download não impedem o backend/player de iniciar.
- Ações da notificação enviadas diretamente ao BotService; não dependem de abrir Activity/WebView.
- Downloads internos salvos na pasta privada do VYBE, com arquivo temporário e renomeação atômica após cópia completa.
- Ao terminar um download, a lista interna é atualizada; download automático ignora faixas já salvas.
- Permissão de notificações solicitada apenas no Android 13+. Internet e WakeLock declarados no Manifest.

## Validação

Validar sintaxe Python, JavaScript e XML localmente. A compilação Android depende de Gradle/SDK e das wheels Chaquopy disponíveis no runner; não declarar APK compilado sem executar o workflow.
