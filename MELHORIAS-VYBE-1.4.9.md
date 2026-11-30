# VYBE 1.4.9 — reformulação visual de todas as telas

## Quatro frentes concluídas
1. Sistema visual global: paleta verde VYBE, fundos, cartões, botões, campos, navegação e estados de foco.
2. Início e descoberta: hero, atalhos, recomendações, busca, filtros, listas e cards responsivos.
3. Biblioteca e offline: segmentos, playlists, mixes, criação, downloads, linhas de músicas e estados vazios.
4. Ferramentas e reprodução: player compacto/expandido, configurações, importação, chat e overlays harmonizados.

## Arquivos alterados
- `app/src/main/assets/bot-musica/painel.html`
- `app/src/main/assets/bot-musica/chat.html`
- `app/src/main/assets/bot-musica/overlay.html`
- `app/src/main/assets/bot-musica/overlay-musicas.html`
- `app/src/main/assets/bot-musica/overlay-unificado.html`
- `app/build.gradle`

## Compatibilidade
- `minSdk 25` mantido (Android 7.1+).
- ABIs `armeabi-v7a` e `arm64-v8a` mantidas.
- Nenhuma lógica de API, reprodução, downloads, autenticação ou persistência foi removida; alterações de interface são CSS aditivo.

## Verificações pendentes
A validação estática de scripts/manifest/ZIP é executada na geração. Compilação Gradle e teste visual em dispositivo Android precisam ser feitos no GitHub Actions/dispositivo.
