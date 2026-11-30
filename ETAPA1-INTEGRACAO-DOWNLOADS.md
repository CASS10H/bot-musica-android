# VYBE 1.5.4 — Etapa 1: unificação e proteção da fila

## Alterações desta etapa

- O endpoint `/api/download/iniciar` agora recebe `origem` (`manual` ou `automatico`).
- `GerenciadorDownloads.iniciar()` registra a origem e retorna o token existente quando já há uma tarefa ativa/pronta para a mesma faixa e usuário.
- A checagem de duplicidade e a criação da tarefa são feitas sob o mesmo lock, evitando a corrida entre pedidos manuais e automáticos.
- A tarefa inicia em `na_fila` e passa para `baixando` quando obtém a vaga do semáforo.
- O endpoint de status informa `origem` e `vid`.
- O download automático chama o mesmo `baixarManual()` e o mesmo endpoint, identificando a origem como `automatico`.
- A interface acompanha os estados `na_fila` e `baixando` sem inventar progresso.

## Limites desta etapa

- O mecanismo de transferência permanece o `yt-dlp` já presente no projeto. SpotDL não foi instalado nem declarado como integrado.
- Não foi implementado um resolvedor SpotDL para baixar áudio de serviços de streaming. A integração futura deve aceitar apenas fontes/arquivos cujo download esteja autorizado e preservar as permissões aplicáveis.
- A fila ainda é mantida em memória; reinicialização do processo pode perder tarefas em andamento.
- O controle de download automático continua na preferência local existente (`tm_auto_download`).
- O Android ainda usa o fluxo nativo existente para copiar o arquivo para a biblioteca privada do app.

## Verificações executadas

- `python -m py_compile` em `downloads.py` e `bot.py`.
- `python -m compileall` no pacote Python.
- `node --check` no JavaScript inline do painel.
- Teste isolado com semáforo bloqueado comprovou que duas solicitações simultâneas da mesma faixa/usuário retornam o mesmo token, e que origem/estado são informados corretamente.

## Não executado

- Compilação Gradle/APK.
- Testes em aparelho Android.
- Testes de streaming concorrente, persistência após reinício, FFmpeg ou fontes externas.
