# VYBE 1.4.7 — fluxo global e navegação

## 1. Navegação centralizada
- Criada `navigateTab()` como ponto único para trocar entre Início, Buscar, Biblioteca, Downloads e Mais/recursos internos.
- Mantém o estado visual da aba principal coerente quando abre ferramentas internas.
- Atualiza dados da tela somente ao entrar na área correspondente.

## 2. Voltar e fechar telas
- Histórico do navegador/WebView atualizado com `pushState` e `popstate`.
- Tecla Escape/BrowserBack fecha primeiro o player expandido, depois a playlist aberta e por fim retorna ao Início.
- A playlist aberta pode ser fechada sem abandonar a Biblioteca.

## 3. Erros e solicitações
- Chamadas da API agora têm timeout de 20 segundos.
- Mensagens claras para timeout, falha de rede, sessão expirada e resposta inválida.
- Erros de ações delegadas deixam de ser silenciosamente descartados: aparecem em toast.

## 4. Consistência de interação
- Botões de navegação marcados explicitamente como `type=button`.
- Estados de foco e toque mais consistentes.
- Animação de troca de página respeita `prefers-reduced-motion`.

## Compatibilidade
- `minSdk 25` (Android 7.1) preservado.
- ABI `armeabi-v7a` e `arm64-v8a` preservadas.
- versionName 1.4.7 / versionCode 12.

## Verificações
- JavaScript embutido em `painel.html`: `node --check`.
- Python do app: `python -m py_compile`.
- XML do Manifest: parse XML.
- ZIP: listagem e teste de integridade.
- APK/Gradle não compilado neste ambiente; executar GitHub Actions e testar no dispositivo.
