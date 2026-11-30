# VYBE 1.4.8 — Tela Tocando Agora

## Quatro melhorias
1. **Hierarquia visual:** cabeçalho mais limpo, capa central com proporção controlada, título/artista agrupados e ações separadas.
2. **Controles de reprodução:** botão principal mais evidente, controles laterais com áreas de toque maiores e ações inferiores em botões identificados.
3. **Barra de progresso interativa:** busca por toque/clique e teclado, com atualização do valor acessível. Usa a duração real do elemento de áudio.
4. **Adaptação de tela:** layout compacto para telas baixas, modo paisagem e respeito a `prefers-reduced-motion`.

## Arquivos alterados
- `app/src/main/assets/bot-musica/painel.html`

## Validação
- Validar JavaScript inline com extração e `node --check`.
- Validar integridade do ZIP.
- A compilação Android e o teste de áudio em aparelho ainda precisam ser executados pelo Gradle/GitHub Actions e em dispositivo real.
