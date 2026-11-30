# VYBE 1.5.4 — Etapa 3: interface de identificação SpotDL

## Implementado

- Adicionado cartão **Identificar pelo Spotify** na aba Downloads.
- Campo aceita link de faixa Spotify e valida o formato antes de chamar o backend.
- Consulta `GET /api/spotdl/status` para exibir se o serviço auxiliar está configurado.
- Consulta `POST /api/spotdl/metadata` usando a sessão já existente do VYBE.
- Exibe título, artista, álbum e duração retornados pelo serviço.
- Mensagens de carregamento, erro e resultado vazio.
- O conteúdo retornado é escapado antes de entrar no HTML.
- Não expõe o token do serviço auxiliar ao navegador.
- Não altera streaming, busca principal, fila, downloads manuais/automáticos nem biblioteca.

## Limite mantido

Esta etapa é somente identificação/metadados. O endpoint de download continua bloqueado até que seja integrado um provedor cuja licença/API permita explicitamente baixar e armazenar o áudio. A identificação via Spotify não concede esse direito.

## Testes

- `python -m py_compile` nos módulos Python do app e do serviço: aprovado.
- `python -m unittest discover -s tests -v` no serviço: 4 testes aprovados.
- `node --check` no JavaScript inline do painel: aprovado.
- Não executados: build APK/Gradle, publicação do serviço, chamada real ao Spotify e teste em aparelho Android.

## Plano geral

O desenvolvimento foi organizado em 5 etapas:
1. Preservar e consolidar o gerenciador de downloads existente.
2. Criar serviço auxiliar SpotDL para identificação/metadados.
3. Integrar a identificação à interface do VYBE. (esta etapa)
4. Integrar uma fonte de áudio com autorização explícita para download/armazenamento e conectá-la à fila existente.
5. Testes Android completos: execução em segundo plano, retomada, cancelamento, duplicidade, armazenamento e build final.


## Atualização após a Etapa 4

O endpoint de download do próprio serviço SpotDL continua bloqueado. A Etapa 4 adicionou um caminho separado para arquivos licenciados do Wikimedia Commons; ele não usa a gravação do Spotify como autorização e não chama `spotdl download`.
