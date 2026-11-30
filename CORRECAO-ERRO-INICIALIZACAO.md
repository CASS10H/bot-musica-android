# Correção de inicialização VYBE

- Import TikTokLive protegido por try/except: falha da dependência não bloqueia importação do backend FastAPI.
- Loop de live encerra de forma controlada se TikTokLive não estiver disponível, sem retry infinito.
- Endpoint GET /health criado para verificação de prontidão.
- BotService aguarda até 25 segundos pela resposta do backend antes de notificar "Ativo"; em falha, exibe notificação de backend não respondido.

## Verificações
- `python -m py_compile` para bot.py/app.py/downloads.py: passou.
- ZIP: integridade verificada.
- Gradle/APK: não compilado. Wrapper tentou obter Gradle, mas DNS/rede não permitiu acesso a services.gradle.org.
- Import TikTokLive exato que aparece na notificação: texto está truncado na captura; não foi possível identificar qual símbolo original falhou. A correção torna a falha tolerável e não substitui a validação com dependências Android/Chaquopy.
