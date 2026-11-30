# Serviço auxiliar SpotDL do VYBE

Este serviço roda separado do app Android. Ele usa Python 3.13 e SpotDL para
identificar uma faixa e devolver metadados ao VYBE. Não exige Termux no celular.

## Endpoints (versão 0.2)

- `GET /health` — informa `download_enabled: true` e o formato configurado.
- `POST /v1/metadata` — `{"url": "<link ou busca>"}`; executa `spotdl save` e
  devolve os metadados normalizados.
- `POST /v1/download` — `{"url": "<link ou busca>"}`; executa `spotdl download`,
  grava o áudio em pasta temporária e devolve o arquivo na própria resposta. A
  pasta é apagada depois do envio.

Os dois endpoints exigem `Authorization: Bearer <SPOTDL_SERVICE_TOKEN>`.

Não há validação de origem da referência: o serviço aceita link do Spotify, de
outra plataforma ou uma busca em texto (`Artista - Faixa`). A única recusa é uma
referência começando com `-`, que o SpotDL interpretaria como opção de linha de
comando.

Variáveis: `SPOTDL_BIN`, `SPOTDL_TIMEOUT` (metadados), `SPOTDL_DOWNLOAD_TIMEOUT`
(download), `SPOTDL_FORMAT` (padrão `mp3`), `SPOTDL_SERVICE_TOKEN` e, para o
SpotDL funcionar sem terminal, `SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET`
(crie um app em https://developer.spotify.com/dashboard). Sem essas credenciais o
SpotDL tenta pedi-las interativamente e falha porque o processo roda com stdin
fechado.

## Responsabilidade de uso

O SpotDL obtém o áudio de serviços de terceiros (YouTube por padrão). Baixar
gravações protegidas pode violar direitos autorais e os termos desses serviços.
Quem publica este serviço responde pelo uso.

## Executar em servidor próprio

```bash
cd spotdl_service
docker build -t vybe-spotdl .
docker run --rm -p 8765:8765 \
  -e SPOTDL_SERVICE_TOKEN='SEU_TOKEN_FORTE' \
  -e SPOTIFY_CLIENT_ID='...' \
  -e SPOTIFY_CLIENT_SECRET='...' \
  vybe-spotdl
```

Proteja o serviço com HTTPS no proxy reverso e não exponha o token no painel web.
O app VYBE chama o serviço por um backend confiável, usando o token no servidor.

## Compatibilidade

O app principal usa Chaquopy/Python 3.11. O serviço auxiliar é isolado em Python
3.13 para não forçar a instalação das dependências do SpotDL dentro do APK.
O script Termux oficial instala ferramentas do ambiente Termux; ele não é um
instalador de APK e não deve ser executado pelo app Android.
