# VYBE 2.8.0 — Reformulação da área Social

Reescrita da experiência social (feed, pessoas, em alta, perfis, playlists e edição
de perfil). Não é repintura: a organização das telas, a navegação e a hierarquia
visual foram refeitas, e o que era formulário dentro de Configurações virou uma
tela de edição própria.

## O que mudou para quem usa

**Social** agora tem cabeçalho próprio (`VYBE · COMUNIDADE` + chip do meu perfil) e
um menu de quatro destinos com o mesmo peso visual:

| Destino | Conteúdo |
|---|---|
| Feed | card de publicação da faixa atual, abas "Seguindo" e "Suas publicações", posts com a capa em destaque |
| Pessoas | busca por @ ou nome, sugestões, seguir/seguindo com estado explícito |
| Em alta | ranking de músicas e de artistas, com o critério (dias e contas) escrito na tela |
| Playlists | suas playlists com o estado público/privado em um toque |

**Perfis** ganharam herói com avatar, nome, @, selos (fundador, verificado, membro,
beta), bio, três números (seguidores, seguindo, publicações) e ações por contexto:
no meu perfil "Editar perfil" e "seguindo" abre a lista de quem eu sigo; no de outra
pessoa, seguir/seguindo. Abaixo vêm Publicações, Playlists públicas e, **só quando a
pessoa permite compartilhamento**, a Atividade musical.

**Editar perfil** é uma tela nova (`#tab-perfiledit`) com três grupos: Informações
pessoais (nome, @, bio), Privacidade (Público/Privado) e Compartilhamento musical
(Ligado/Desligado), cada opção com o que ela significa. O rodapé da bio conta
caracteres e o salvamento responde no próprio botão.

**Configurações** deixou de editar o perfil social: ficou um cartão-atalho com avatar,
nome e @ que abre o perfil no Social.

## O que mudou por dentro

- `painel.html`: `#tab-social` reescrito, `#tab-perfil` reescrito, novo
  `#tab-perfiledit`, novo símbolo de ícone `i-chevron` e o cartão-atalho em `#tab-cfg`.
- `js/social.js`: reescrito (683 linhas). Renderização por estado (`SOC`), esqueletos
  de carregamento, estados vazios com ação, compositor que lê a faixa atual do player
  e respeita `compartilha`, lista "quem você segue", e a edição com estado em
  `SOC.form` (sem checkbox escondido no HTML).
- `js/painel.js`: `perfiledit` entra em `TAB_IDS`/`PRIMARY_TAB`; `navigateTab('social')`
  chama `socAbrirSocial()` (funciona também por histórico/hash); `renderPlayer`
  atualiza o compositor.
- `css/painel.css`: bloco **4.0 — Social 2.8** substitui o bloco 2.7.0 (removido
  inteiro, 5,7 KB de CSS morto). Acento turquesa `#2fe3c4` escopado em
  `#tab-social/#tab-perfil/#tab-perfiledit` (e herdado pela playlist compartilhada),
  sobre o verde profundo dos temas escuros, com variante para o tema claro.

Nenhum endpoint novo. Contadores, listas e permissões continuam vindo do servidor
(`/api/social/*`); o cliente não calcula números nem decide quem pode ver o quê.

## Regras de layout seguidas

- Nada de `height` fixo: quem reserva espaço é `--barra`/`--gutter` do app.
- Menu interno não corta rótulo: até 430px os ícones saem e os quatro rótulos cabem;
  abaixo de 340px a tipografia encolhe (sem reticências nos destinos).
- Alvos de toque com pelo menos 38–44px; nenhum botão depende só de cor para indicar
  estado (texto + ícone + `aria-pressed`).
- Coluna centralizada (760px) em tablet/paisagem, para a linha de texto não esticar.

## Verificação

- `python -m unittest discover -s tests` → **348 testes OK** (inclui os novos
  `tests/test_social_28.py`, 10 casos, e a acessibilidade `test_todo_campo_tem_rotulo`).
- Harness Chromium/CDP (`.agent_tmp/social_audit.py`): 7 telas × 7 resoluções
  (320×568 → 915×412) → **0 problemas**: sem rolagem horizontal, sem elemento fora
  da tela, sem conteúdo inalcançável no fim da rolagem (mini player + barra), sem
  corte no menu.
- Interações exercitadas: seguir/deixar de seguir, lista "quem você segue", publicar,
  apagar, abrir playlist compartilhada, salvar playlist, publicar/despublicar playlist,
  alternar privacidade e compartilhamento, salvar perfil (com feedback), estados vazios
  e esqueletos.

## Pendências conhecidas

1. **Foto de perfil**: não existe upload no backend (sem Supabase Storage e sem
   endpoint de avatar). A tela de edição mostra o avatar atual e diz que ele vem da
   conta — não há botão falso.
2. **Lista de seguidores**: só existe `/api/social/seguindo` (quem eu sigo). Mostrar
   "quem me segue" exige endpoint novo.
3. **Atividade musical em tempo real** (o que a pessoa está ouvindo agora) exigiria
   endpoint/presença; hoje a seção mostra as faixas que ela compartilhou, apenas
   quando o compartilhamento está ligado.
