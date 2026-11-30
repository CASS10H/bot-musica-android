# VYBE 1.5.1 — Modo Offline

## O que foi adicionado
- Músicas salvas pelo recurso de download interno são verificadas antes de qualquer tentativa de streaming.
- O player pode tocar o arquivo local sem conexão com a internet.
- Controle Modo offline na aba Downloads: quando ativado, somente faixas baixadas são elegíveis; faixas sem cópia local são ignoradas.
- O modo offline é lembrado no aparelho pelo painel e reaplicado à sessão local.
- Botão Baixar playlist inteira, com transferências sequenciais, ignorando arquivos já baixados e mostrando o andamento.
- Autoplay em modo offline escolhe apenas músicas com arquivo local.
- Metadados são validados com basename para impedir caminhos fora da pasta privada.

## Armazenamento
Os arquivos continuam em `filesDir/bot-musica/downloads`, dentro do armazenamento privado do VYBE. Não é necessário pedir permissão de armazenamento para esse fluxo e os arquivos permanecem após fechar/reabrir o app. Desinstalar o aplicativo remove os dados privados do app.

## Limitações honestas
- O download de playlist exige internet durante a transferência.
- Reprodução offline só funciona para músicas que terminaram de baixar e aparecem na aba Downloads.
- O APK precisa ser compilado e testado em aparelho real; esta entrega valida código e estrutura, não substitui teste de reprodução sem rede.
