# VYBE 1.5.0 — Fila inteligente e reprodução contínua

## O que mudou
- Reprodução automática com seleção ponderada da biblioteca: favoritas recebem prioridade e faixas muito tocadas perdem peso.
- Evita repetir as últimas oito faixas quando há alternativas disponíveis.
- Se a biblioteca for pequena, relaxa a restrição de recentes, mas evita repetir imediatamente a faixa anterior.
- Botão Aleatório embaralha somente as faixas pendentes.
- Ação Tocar a seguir move uma faixa pendente para o início da fila.
- Remoção individual e limpeza da fila continuam disponíveis.
- A ordem persistida das playlists não é alterada pelo embaralhamento da fila.
- Mantidos minSdk 25, ARMv7 e ARM64.

## Arquivos alterados
- `app/src/main/python/bot.py`
- `app/src/main/assets/bot-musica/painel.html`
- `app/build.gradle`

## Validação
A validação estática de Python, JavaScript, XML e integridade do ZIP deve ser concluída antes da compilação. A reprodução contínua real depende do painel conectado para reportar o fim da faixa ao servidor.
