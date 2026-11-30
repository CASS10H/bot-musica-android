# VYBE 1.4.5 — correção do download interno e automático

## Alterações
- Fixado `yt-dlp==2026.10.26` para builds reproduzíveis com Python 3.11; a versão atual do pacote declara suporte a Python 3.11+.
- O gerenciador baixa uma faixa por vez no Android para reduzir pressão de memória/rede.
- Adicionadas tentativas de recuperação (até 3 ciclos), retries de rede/fragmentos, timeout de socket e limpeza de arquivos parciais.
- A conclusão só é publicada depois de localizar e validar um arquivo de áudio real, não vazio.
- O Android aguarda até 180 s por leitura e verifica o total de bytes antes de finalizar o arquivo.
- A API impede iniciar novamente uma faixa que já esteja salva e íntegra no diretório privado do VYBE.
- O download automático atualiza a biblioteca interna antes de iniciar e aplica intervalo de segurança para evitar ciclos de repetição da mesma faixa após uma falha.
- Versão incrementada para 1.4.5 / versionCode 10.

## Fluxo esperado
1. Usuário toca em Baixar ou ativa Baixar automaticamente.
2. O VYBE solicita o áudio ao backend local.
3. O backend tenta recuperar falhas temporárias e informa progresso.
4. O Android copia o arquivo para `filesDir/bot-musica/downloads` usando `.part`.
5. O app verifica bytes, finaliza o arquivo e grava metadados JSON.
6. Só então o backend temporário é descartado e a lista de downloads é atualizada.

## Limitações que ainda exigem teste no aparelho
- A extração do YouTube pode falhar por bloqueios, mudanças do site, região, rede ou exigência de JavaScript/cookies; retries não contornam bloqueios de acesso.
- O build Gradle/APK não foi executado neste ambiente. Validar pelo GitHub Actions e testar um download real em Android 7.1 e Android 13+.
- O download automático permanece condicionado à opção ativada pelo usuário e às restrições de reprodução/origem do conteúdo.
