# VYBE 1.5.2 — Correção do fluxo de playlists

## O que mudou
- Botão `＋` no cabeçalho agora abre o formulário de criação e rola até ele, deixando a ação visível.
- Ao abrir uma playlist, há um botão destacado `＋ Adicionar músicas`.
- O menu de três pontos de cada playlist também oferece `Adicionar músicas`.
- O modo de adição abre a coleção completa (`filtro=todas`), com busca por música/artista e botões `+` por faixa.
- Após adicionar uma faixa, o botão muda para confirmação e fica desativado para evitar toque duplicado; o usuário permanece na seleção para adicionar várias músicas.
- `Voltar` retorna à playlist, atualiza a contagem e mostra as faixas incluídas.
- Playlist vazia agora apresenta chamada clara para escolher músicas.
- Layout dos cartões, cabeçalho da playlist e controles foi reorganizado para telas pequenas.
- Exportação CSV e ações existentes foram preservadas.

## Compatibilidade
- minSdk 25 (Android 7.1)
- ABIs armeabi-v7a e arm64-v8a
- versionCode 17 / versionName 1.5.2

## Validações executadas
- JavaScript inline: `node --check` aprovado.
- Python: 3 arquivos compilados em memória sem erro de sintaxe.
- AndroidManifest.xml: XML válido.
- ZIP: integridade verificada após empacotamento.

A compilação Gradle e o teste funcional em aparelho Android ainda precisam ser executados pelo GitHub Actions e no dispositivo.
