# Etapa 2 a 8 — Social Music no VYBE 2.7.0

Relatório do que saiu do papel depois da auditoria da Etapa 1 (`ETAPA1-AUDITORIA-SOCIAL.md`).
Cada seção diz onde está o código, o que foi verificado e o que deixou de fora.

## 1. Decisões aplicadas (as 5 da auditoria)

| Decisão | Como ficou |
| --- | --- |
| Handle (@) | Derivado do nome na migração (sufixo nos duplicados) e **editável uma única vez** — `handle_editado` trava depois |
| Perfil público por padrão? | **Não.** Nasce privado; só aparece na busca, no feed e no ranking depois de ligar "Perfil público" |
| Compartilhar escuta | **Só por ação explícita**: botão "Publicar" com a música tocando e a chave "Compartilhar o que estou ouvindo" ligada |
| Foto de perfil | Iniciais nesta versão (sem Storage) |
| Barra inferior | 6º item **Social**, conferido em 320, 360 e 412 px |

## 2. Banco (Etapa 2)

SQL em `supabase/social/`, aplicado no projeto `fpqzxqkgkpkbykfceihb`:

- `01-perfis.sql` — `profiles` ganha `handle` (único, `^[a-z0-9_.]{3,20}$`), `bio`, `avatar_url`,
  `is_public`, `share_activity`, `handle_editado`; trigger `normalizar_handle` + `handle_new_user`
  reescrito (`SECURITY DEFINER`, `search_path` fixo).
- `02-relacoes.sql` — `user_follows(follower, followee)` com `check follower <> followee`,
  `social_posts(kind 'track'|'playlist', track_key, title, artist, artwork_url, playlist_id, texto)`
  e índices para o cursor do feed (`created_at`, `user_id`).
- `03-politicas.sql` — RLS ligado em tudo. Perfil público: leitura por autenticado; privado:
  só o dono. `user_follows`: só os envolvidos leem, só o `follower` escreve. `social_posts`:
  leitura só de quem segue o autor **e** quando o autor publica (perfil público + atividade);
  escrita só do próprio `user_id`.
- `04-funcoes.sql` — contadores e rankings em `SECURITY DEFINER` com `search_path` fixo:
  `social_contagens(ids)`, `social_top_tracks(dias, min_ouvintes, limite)`,
  `social_top_artistas(dias, min_ouvintes, limite)`, `social_sugestoes(limite)`.
- `05-tags-membro.sql` — `member_tags` (catálogo) + `user_tags` (concessão), 13 tags migradas.

Nada de número inventado no cliente: seguidores, publicações e ranking vêm do banco.

## 3. Backend (Etapas 3 a 7)

`app/src/main/python/social.py` fala com o PostgREST usando **o JWT do usuário** — o RLS decide.
Rotas em `bot.py` (todas respondem erro em português, nunca 200 com corpo vazio):

| Rota | O que faz |
| --- | --- |
| `GET /api/social/eu` | meu perfil, tags, contadores |
| `POST /api/social/eu` | bio, toggles e handle (1x) |
| `GET /api/social/sugestoes` | quem seguir (motivo explicado) |
| `GET /api/social/pessoas?q=` | busca por @ ou nome (só perfis públicos) |
| `GET /api/social/quem-sigo` | lista de seguidos |
| `POST /api/social/seguir` / `deixar` | seguir / deixar de seguir |
| `GET /api/social/feed?aba=&antes=` | feed paginado por cursor (`seguindo` ou `voce`) |
| `POST /api/social/publicar` | publica a música que está tocando |
| `DELETE /api/social/publicacoes/{id}` | apaga publicação própria |
| `GET /api/social/perfil/{handle}` | perfil público + publicações + playlists |
| `GET /api/social/playlist/{id}` | playlist compartilhada e faixas |
| `POST /api/social/salvar-playlist` | copia para a biblioteca local (sem duplicar faixa) |
| `GET /api/social/minhas-playlists` | minhas playlists e se estão públicas |
| `POST /api/social/publicar-playlist` | publica/despublica (cria e apaga o post) |
| `GET /api/social/em-alta` | faixas e artistas + **critério usado** |
| `POST /api/social/tocar` | toca uma faixa vinda do Social |

Sem conta na nuvem a rota responde **409** (e não 401, para a tela não confundir com sessão
expirada e deslogar quem usa o app só no aparelho).

## 4. Interface (Etapas 3 a 7)

- `assets/bot-musica/js/social.js` — aba Social (Feed / Pessoas / Em alta / Playlists),
  perfil, playlist compartilhada, cartão "Meu perfil social" nas Configurações.
- `painel.html` — 6º destino na barra, painéis `tab-social`, `tab-perfil`, `tab-plsocial`,
  cartão `#social-eu-card`, 9 ícones novos.
- `painel.css` — bloco "2.7.0: Social Music" e ajuste da barra para 6 itens.

Detalhes de acabamento conferidos no harness HTML (320/360/412 px): rótulos da barra sem
reticências, pílulas do segmentado em uma linha, iniciais nos avatares sem foto, plural correto
("1 publicação"), playlist compartilhada com play e "salvar na biblioteca".

## 5. Privacidade

- Perfil privado **não** aparece na busca nem pode ser seguido (403 claro).
- Feed só entrega post de perfil público **com** compartilhamento ligado.
- Desligar "Compartilhar o que estou ouvindo" esconde as publicações antigas sem apagá-las.
- Histórico de escuta nunca é exposto: o ranking só devolve agregado (dias ouvidos, contas).
- Nenhuma chave administrativa no APK (conferido no `app.imy` do artefato).

## 6. Testes (Etapa 8)

`tests/test_social_27.py` sobe um PostgREST falso em `127.0.0.1` e exercita o módulo de verdade
(HTTP, URLs, filtros, cursor, erros) com as mesmas regras de RLS que importam: 32 casos.
Suíte completa: **338 testes, todos passando**.

Cobrem: handle 1x e inválido, bio/toggles, busca só de público, sugestão com motivo,
seguir/deixar, seguir a si mesmo (400), perfil privado (403), feed vazio com aviso, feed
paginado sem repetir, publicar sem consentimento (403 com instrução), apagar, playlist privada
(404), publicar/despublicar playlist, salvar playlist sem duplicar, em alta com fallback
explicado, tocar faixa do feed, tag só por admin (403), e as ligações da interface.

## 7. Build e publicação

- `version.json` → **2.7.0 / code 65**; APK assinado em `app/build/outputs/apk/release/`.
- `VYBE-2.7.0.apk` publicado em `/workspace/public/APKs` com entrada em `versoes.json`.

## 8. O que ficou de fora (de propósito)

- Foto de perfil (Storage), curtidas, comentários, notificações e moderação/denúncia.
- Feed "em alta" com recorte social (hoje é o ranking de escuta, com critério declarado).
- Plano premium: `member_plans`/`user_memberships` existem vazios, sem tela.
- Publicar playlist direto do painel da playlist (hoje é pela aba Social → Playlists).

## 9. Como continuar

1. Aplicar `supabase/social/*.sql` em um projeto novo, nesta ordem (ver `supabase/LEIA-ME.md`).
2. `python -m unittest discover -s tests` antes de mexer em `social.py`.
3. Para foto de perfil: criar bucket, política por `owner = auth.uid()` e trocar `socIniciais`
   por upload — o resto da interface já lê `avatar_url`.
