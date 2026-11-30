# VYBE 2.9.0 — Social redesenhado, com a cor do tema

Duas coisas mudaram aqui, e a segunda é a que importa.

## 1. O Social perdeu a cor própria

Até a 2.8.1 a área Social tinha um turquesa fixo (`--soc-ac:#2fe3c4`), com um
segundo turquesa só para o tema claro. Era uma ilha de cor dentro de um app
verde: o feed, o perfil e a edição de perfil não conversavam com o resto.

Agora os tokens do Social **apontam para os do tema**:

```css
#tab-social,#tab-perfil,#tab-perfiledit,#tab-plsocial{
  --soc-ac:var(--ac);        /* destaque: pílula ativa, play, CTA */
  --soc-ac-2:var(--ac2);
  --soc-ink:var(--onac);     /* texto sobre o destaque */
  --soc-halo:var(--acglow);
  --soc-ln:var(--edge);
  --soc-sup:var(--s2);
  --soc-sup-2:var(--s3);
  --soc-ac-tx:var(--ac);     /* destaque como texto/ícone */
}
```

Consequência prática: trocar de tema, ligar o modo claro ou usar um tema
alternativo (roxo, OLED, meia-noite, floresta, vinho, grafite) muda o Social
junto com o resto, sem nenhuma regra extra. Há teste garantindo que nenhuma cor
fixa sobrou no bloco e que o modo claro não redefine o destaque.

Uma exceção deliberada: `--soc-ac-tx`, que no tema claro vira `#0f8a3d`. Não é
identidade, é contraste — verde `#1ed760` como texto sobre branco dá 2,1:1 e
reprova em AA. Preenchimentos continuam usando `--soc-ac`.

## 2. Redesign de verdade, não troca de cor

O bloco `4.0 — Social 2.8` do `painel.css` foi substituído por
`5.0 — Social 2.9`, reescrito com uma linguagem só: superfície + borda de 1px,
sem pilha de sombras, sem `backdrop-filter`, raio 16, respiro de 10px.

O que mudou de estrutura:

- **Navegação segmentada.** As quatro seções (Feed, Pessoas, Em alta, Playlists)
  viraram um seletor com trilho e pílula preenchida no destino ativo, em vez de
  quatro botões soltos. Em telas até 430px os ícones saem e ficam só os rótulos,
  para nada ser cortado.
- **Perfil com abas.** Publicações, Playlists e Atividade deixaram de ser três
  seções empilhadas e passaram a ser abas com contador e sublinhado no destaque.
  O conteúdo das três continua no DOM — esconder por `.hide` —, então trocar de
  aba não recarrega nada e nada some. A aba Atividade só aparece quando a pessoa
  compartilha o que ouve.
- **Números do perfil** viraram uma linha com divisórias, em vez de três caixas.
- **Cartão de publicação**: autor com nome, @ e tempo numa linha, selos abaixo
  (antes disputavam a mesma linha e cortavam o tempo), faixa com capa maior e
  botão de play de 44px.
- **Pessoas**: linha com avatar, nome, @, contagem e "Seguir" em contorno; quem
  você já segue perde o preenchimento e fica discreto.
- **Em alta**: número tabular, três primeiros no destaque.
- **Editar perfil**: mesma organização de grupos, agora com o destaque do tema,
  foco visível nos campos e a mesma barra de salvar.

Nada de função nova: os ganchos `data-social`, `data-feed`, `data-perfil`,
`data-perfil-ir`, `data-perfil-seguindo`, `data-socplay`, `data-plsocial`,
`data-apagar`, `data-capa-tema` e `data-pe-opcao` continuam iguais. O único
gancho novo é `data-perfil-sec`, para as abas.

## Verificação

- **380 testes OK** (`python -m unittest discover -s tests`), incluindo
  `tests/test_social_29_redesign.py`: tokens apontando para o tema, ausência de
  cor fixa, modo claro sem destaque próprio, três abas com `role`/`aria`,
  contadores nas abas, aba Atividade condicionada ao compartilhamento e alvos de
  toque ≥32px nos botões principais.
- **Auditoria de layout no harness CDP**: 7 telas × 7 resoluções (320×568,
  360×640, 390×844, 412×915, 768×1024, 844×390, 915×412) → **0 problemas**
  (sem rolagem horizontal, sem elemento fora da tela, sem conteúdo sob o mini
  player, sem corte no seletor de seções).
- Conferido no navegador que a pílula ativa usa o `--ac` do tema nos três casos
  testados (escuro, claro e roxo) e que clicar em "Playlists" alterna as seções.

## O que ficou de fora

O prompt mestre pede redesign das 10 etapas (home, busca, biblioteca, player,
downloads, configurações, telas auxiliares). Esta entrega cobre a **etapa 06
(Social)** e o sistema de tokens que ela usa. As demais etapas seguem pendentes
e não foram tocadas — nenhuma tela fora do Social mudou de aparência.
