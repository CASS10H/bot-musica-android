# VYBE 1.5.4 — Etapa 4: provedor de áudio licenciado

## Provedor escolhido: Wikimedia Commons

A integração usa a API oficial do Wikimedia Commons para pesquisar arquivos de áudio e consultar os metadados de cada arquivo antes de oferecê-lo para download.

Critérios de elegibilidade implementados:
- MIME precisa ser áudio e a extensão precisa pertencer à lista suportada pelo VYBE.
- Arquivo original precisa vir de `upload.wikimedia.org` por HTTPS.
- Licença precisa ser identificada sem ambiguidade como CC0, CC BY ou CC BY-SA.
- Autor/atribuição precisa estar presente nos metadados.
- Arquivos acima de 200 MB são descartados.
- A licença e a URL do arquivo são consultadas novamente imediatamente antes de iniciar a transferência.
- O usuário precisa abrir a página do arquivo e acionar explicitamente “Conferi a licença — baixar”.
- Não são aceitas licenças NC, ND, GFDL isolada, “all rights reserved”, metadados sem licença ou sem autoria.

A página de origem, a licença e a atribuição são salvas no JSON de metadados ao lado do arquivo offline e exibidas na lista de downloads.

## Por que Jamendo não foi usado

A API Jamendo expõe `audiodownload_allowed`, mas os Termos de Uso da API, cláusula 3.3, proíbem aplicativos especificamente projetados para armazenar conteúdo em cache ou oferecer acesso offline. Por isso, apesar do campo de permissão por faixa, Jamendo não é compatível com a finalidade de downloads offline do VYBE e foi descartado.

## Integração com o gerenciador existente

- `GerenciadorDownloads` recebeu uma entrada genérica `iniciar_provedor`.
- O provedor Wikimedia Commons é registrado na mesma instância `GER_DL`.
- Fila, semáforo de concorrência, token temporário, status, cancelamento, deduplicação por usuário/provedor/arquivo, entrega nativa e limpeza continuam usando o gerenciador existente.
- A URL de arquivo não vem do navegador: o backend recebe apenas o ID da página e consulta novamente a API oficial.
- Download não utiliza SpotDL nem YouTube como fonte de áudio.
- Os downloads antigos continuam funcionando pelo caminho original; nenhuma rota anterior foi substituída.

## Limitações jurídicas e de catálogo

O Wikimedia Commons informa que os arquivos são disponibilizados sob licenças livres ou domínio público, mas também alerta que os dados de licença/autoria fornecidos por quem envia os arquivos não têm garantia absoluta. Por isso o VYBE exige metadados de licença e autoria, exibe a página original e exige confirmação do usuário. Isso reduz risco, mas não substitui a verificação do titular nem aconselhamento jurídico.

A busca pode não encontrar a gravação original do Spotify. O resultado do Commons é apenas um arquivo candidato; o usuário deve confirmar que é a gravação correta e conferir a página de origem. Não existe conversão automática do Spotify ID em um arquivo de áudio.

## Arquivos principais

- `app/src/main/python/audio_providers.py` — cliente e validação de licença Wikimedia Commons.
- `app/src/main/python/downloads.py` — integração do provedor com a fila existente.
- `app/src/main/python/bot.py` — endpoints de status, busca e início do download.
- `app/src/main/assets/bot-musica/painel.html` — busca de candidato e confirmação do usuário.
- `app/src/main/java/br/com/botmusica/app/MainActivity.kt` — formatos de áudio e gravação da atribuição/licença no sidecar.

## Referências

- https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia
- https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia/licenses
- https://commons.wikimedia.org/wiki/Commons:Machine-readable_data
- https://www.mediawiki.org/wiki/Extension:CommonsMetadata
