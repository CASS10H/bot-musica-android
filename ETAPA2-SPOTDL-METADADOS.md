# VYBE 1.5.4 — Etapa 2: serviço auxiliar SpotDL para identificação

## Implementado

- Criado `spotdl_service/`, isolado do runtime Chaquopy do app.
- Serviço auxiliar executa `spotdl save` (operação de metadados), nunca `spotdl download`.
- Aceita somente URL/URI de faixa Spotify; rejeita URLs arbitrárias.
- API protegida por token Bearer configurado no servidor.
- Normaliza título, artista, álbum, duração, ID, ISRC e capa.
- Criado `spotdl_bridge.py` para comunicação HTTPS entre VYBE e serviço auxiliar.
- Criados `/api/spotdl/status` e `/api/spotdl/metadata`, protegidos pela sessão normal do VYBE.
- Serviço informa explicitamente `download_enabled: false`.

## Compatibilidade e motivo da separação

O app usa Chaquopy/Python 3.11. O script Termux indicado pelo usuário instala Python
3.13 e dependências nativas dentro do ambiente Termux; não é um instalador embutível
no APK. Por isso o SpotDL foi separado em um serviço Python 3.13, sem exigir Termux
no celular. O serviço deve ser publicado em HTTPS e configurado no ambiente do VYBE.

## Limite de download

A documentação oficial do SpotDL diz que a fonte de áudio padrão é YouTube. Ter
metadados de uma faixa Spotify não concede autorização para obter a gravação. Assim,
o endpoint `/v1/download` responde HTTP 409 enquanto não houver um provedor de áudio
com permissão explícita de download/armazenamento. Não foi adicionado fallback que
contorne essa regra. O gerenciador manual/automático existente continua intacto.

## Testes desta etapa

- Testes unitários de validação de URL, normalização e chamada `spotdl save` com
  processo simulado.
- Compilação sintática dos módulos Python.
- Não executado: instalação real do SpotDL, acesso Spotify, serviço remoto, build APK
  ou teste em aparelho. A integração de metadados depende de configurar/deployar o
  serviço auxiliar e ainda não aparece como botão na interface.
