# VYBE 1.5.3 — correção dos controles da notificação

## Causa encontrada
O BotService enviava POST diretamente para endpoints que exigem autenticação. Essa chamada não levava os cookies/sessão do WebView, então o backend respondia como player indisponível.

## Correção
- Ações Anterior, Play/Pause e Próxima agora abrem/retornam à MainActivity via PendingIntent.
- MainActivity executa os comandos pelo WebView, com `credentials: include`, reutilizando a sessão autenticada.
- Definidos os identificadores das três ações de notificação.
- Erros HTTP e respostas `ok=false` agora são apresentados ao usuário em vez de falharem silenciosamente.
- A ação Parar continua sendo tratada diretamente pelo serviço.

## Limitação de validação
O ZIP foi atualizado e os fontes foram inspecionados. A compilação Gradle e o teste em aparelho Android ainda precisam ser executados.
