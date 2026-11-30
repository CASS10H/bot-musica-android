# Etapa 1 — Auditoria do VYBE para o Social Music

Data: 24/11/2026. Base auditada: `VYBE-1.5.4` (versão publicada 2.6.4, code 64).
Nada foi alterado no app nem no banco nesta etapa: só leitura de código e de esquema
(consultas `select` via API de gerenciamento).

---

## 1. Como o VYBE funciona hoje

| Camada | O que é |
| --- | --- |
| Android | Kotlin (`MainActivity`, `Player`, `PlaybackService`, `MusicVault`, `TikMusicAuth`, `Atualizador`). Pacote `br.com.botmusica.app`. |
| Backend | Python 3.11 embutido (Chaquopy): FastAPI em `127.0.0.1`, 123 rotas em `bot.py` (191 KB) + `downloads.py`, `cofre.py`, `recomendador.py`, `conta_supabase.py`, `atualizacoes.py`. |
| Interface | WebView com SPA única em `assets/bot-musica/` (`painel.html` 65 KB, `js/painel.js` 165 KB, `css/painel.css` 115 KB). |
| Dados locais | SQLite no aparelho. |
| Dados de conta | Supabase (`fpqzxqkgkpkbykfceihb`), acessado **pelo Python** com o JWT do usuário (nunca com `service_role`). |
| Testes | 306 testes em 31 arquivos (`unittest`), rodando com `BOT_DATA_DIR` temporário. |

### 1.1 Autenticação e identidade

- Login local: `usuarios(nome UNIQUE, senha, sal)` + cookie `sessao` (30 dias) resolvido em
  `auth(req)`; a sessão viva fica em `SESSOES` (memória).
- Conta na nuvem: `TikMusicAuth` (Android) e `conta_supabase.py` (PC) fazem
  `auth/v1/token` (senha ou refresh) e o painel amarra o JWT ao servidor local em
  `POST /api/auth/supabase` → `Sessao.supabase_uid` / `supabase_token`.
- Cadastro só por convite (`convites` + Edge Function `register-with-invite`).
- Administração: `app_metadata.role = "admin"` no JWT, checado por `eh_admin()` (SQL) e
  `conta_supabase.eh_admin()` (Python). `/api/admin/usuarios` é o único endpoint de admin.
- `profiles` nasce por trigger `handle_new_user` (SECURITY DEFINER, `search_path` vazio).

### 1.2 Reprodução

`loop_player` no Python é dono da fila (`seq`/`atual`); o áudio toca no `PlaybackService`
(MediaSessionService + ExoPlayer, com trava de CPU e recuperação de erro desde a 2.6.4).
O painel só reflete `/api/estado`. Faixa tocada vira linha em `escuta` (local) e, no sync,
linha em `play_history` (nuvem) — chave de deduplicação `history:{uid}:{vid}:{played_at}`.

### 1.3 Biblioteca, playlists e downloads

- `biblioteca(uid, vid, tocadas, ultima, favorita)` + `faixas` (metadados).
- `playlists_local` / `playlist_tracks_local` com espelho em `playlists` /
  `playlist_tracks` na nuvem; a coluna **`is_public` já existe** nas duas pontas, mas
  **nenhuma tela a usa** e o RLS não libera leitura pública.
- Downloads são do aparelho (2.6.4), com cofre AES; `resumo_espaco()` e
  `downloads_do_aparelho()` são a fonte da verdade.

### 1.4 Navegação atual

Cinco destinos fixos na barra inferior: `fila` (Início), `search`, `bib`, `downloads`,
`mais`. Em "Mais": `imp`, `chat` (só na live), `ov`, `arq`, `cfg`, `sis`. Aba
`pl` (playlist aberta) é secundária. `TAB_IDS`/`PRIMARY_TAB` em `painel.js`.

---

## 2. Supabase: o que existe de verdade (verificado no banco)

Projeto `fpqzxqkgkpkbykfceihb`, schema `public`, RLS ligado em todas as tabelas.

| Tabela | Colunas | Linhas (aprox.) | RLS |
| --- | --- | --- | --- |
| `profiles` | `id`, `display_name`, `created_at` | 13 | dono + admin leem |
| `user_settings` | `user_id`, `settings jsonb`, `updated_at` | 13 | dono |
| `favorites` | `user_id`, `track_key`, `title`, `artist`, `artwork_url`, `source_url`, `duration_ms`, `created_at` | 8 | dono |
| `playlists` | `id`, `user_id`, `name`, `description`, `cover_url`, `is_public`, `created_at`, `updated_at` | 4 | dono + admin leem |
| `playlist_tracks` | `id`, `playlist_id`, `user_id`, `track_key`, `title`, `artist`, `album`, `duration_ms`, `artwork_url`, `source_url`, `position`, `created_at` | 296 | dono, com `exists` na playlist |
| `play_history` | `id`, `user_id`, `track_key`, `title`, `artist`, `artwork_url`, `played_at` | 983 (1057 em 30 dias) | dono + admin leem |
| `devices` | `id`, `user_id`, `device_name`, `last_seen`, `created_at` | 23 | dono + admin leem |
| `convites` | `codigo`, `criado_por`, `criado_em`, `usado_por`, `usado_em`, `expira_em`, `nota` | 3 | admin |

Funções: `eh_admin()`, `handle_new_user()` (trigger de cadastro), `resgatar_convite()`,
`liberar_convite()`, além de `rls_auto_enable()` (event trigger que liga RLS em tabela nova).
Edge Functions: `register-with-invite`, `delete-account`.

### 2.1 Volume real de dados (base para rankings, sem inventar número)

- 13 contas; **7** já ouviram algo.
- 1057 escutas nos últimos 30 dias; 129 faixas distintas.
- Distribuição desigual: uma conta concentra 923 escutas/84 faixas; as outras, de 2 a 53.
- **86 pares** de escutas quase idênticas (mesmo usuário, mesma faixa, < 60 s de diferença)
  → contagem ingênua inflaria o ranking. Deduplicação é obrigatória.

### 2.2 Lacunas para o Social

| Precisa | Situação |
| --- | --- |
| @ único e estável | Não existe. `profiles.display_name` não é único e **já há 1 duplicado**. O nome só é único dentro do SQLite de cada aparelho. |
| Foto de perfil | Não existe em lugar nenhum: `profiles` não tem `avatar_url` e a UI usa iniciais (`avEl`). |
| Seguir pessoas | Não existe. |
| Feed / publicações | Não existe. |
| Compartilhar playlist | Coluna `is_public` existe, mas sem tela e sem política de leitura pública. |
| Em alta | Impossível hoje: `play_history` é privada (RLS dono+admin) e não tem índice por faixa/data. |
| Tags de membro | Não existe. |
| Consentimento / privacidade | Não existe: nenhuma flag de "mostrar atividade", bio ou perfil público. |
| Planos/assinatura | Não existe (e o prompt manda **não** prometer Premium). |
| Recomendação de pessoas | Só existe `recomendador.py`, que recomenda **músicas** (local), não pessoas. |

---

## 3. Riscos e dependências

1. **RLS é o risco principal.** Toda leitura nova (perfil público, feed, ranking) entra por
   política nova. Política errada em `profiles` expõe nome de todo mundo; em `play_history`,
   expõe histórico. Regra: `play_history` **continua privada** — ranking e sugestões saem de
   função `SECURITY DEFINER` com `search_path` fixo que devolve só agregado/ids + motivo.
2. **Handle sem colisão.** Migração precisa backfill a partir de `display_name` normalizado e
   desempatar duplicados (sufixo). Sem isso, "@fulano" aponta para duas pessoas.
3. **Sem `service_role` no cliente** (regra do projeto e do prompt). Tudo o que precisa de
   privilégio (ranking, sugestões, concessão de tag) vira função no banco, não código no APK.
4. **Migração em produção** precisa ser aditiva e transacional; a API de gerenciamento permite
   rodar SQL, mas não há ambiente de ensaio. Plano: `begin; … commit;` com validação e
   `rollback` documentado (tabelas novas são `drop`áveis; colunas novas, idempotentes).
5. **Base pequena.** 13 contas e 7 ouvintes: feed e "Em alta" vão nascer quase vazios. O app
   vai mostrar estado honesto ("ainda em formação"), nunca número inventado.
6. **Sem consentimento não há feed.** Publicar histórico automaticamente seria violação de
   privacidade — e o prompt proíbe. Compartilhamento será explícito (ação do usuário) e o
   perfil nasce **privado**.
7. **Navegação.** Cinco destinos na barra; o prompt proíbe remover. Sexto item aperta telas
   pequenas (fonte 10 px, ícone 23 px, alvo de 48 px) — precisa de teste em 320 px de largura.
8. **Duas plataformas.** O mesmo Python roda no PC (`pc/`), onde pode não haver sessão
   Supabase: o módulo social precisa degradar sem quebrar a tela.

---

## 4. Plano por etapas

### Etapa 2 — Banco e segurança (só SQL, sem UI)

Arquivos: `supabase/social/01-esquema.sql`, `02-politicas.sql`, `03-indices.sql`,
`04-funcoes.sql`, mais seção nova em `supabase/LEIA-ME.md`.

- `profiles` + `handle` (único, `^[a-z0-9_.]{3,20}$`), `bio`, `avatar_url`, `updated_at`,
  `is_public` (padrão **false**), `share_activity` (padrão **false**).
- `user_follows(follower, followee, created_at, pk(follower,followee), check follower<>followee)`.
- `social_posts(id, user_id, kind 'track'|'playlist', track_key, title, artist, artwork_url,
  playlist_id → playlists(id) on delete cascade, created_at)` + índice `(created_at desc, id)`.
- `member_tags(codigo, rotulo, descricao, cor)` (catálogo) e
  `user_tags(user_id, tag, granted_by, granted_at, reason, revoked_at, revoked_by)` com
  `granted_by` obrigatório — usuário comum **não** consegue conceder (policy só admin).
- `member_plans` / `user_memberships`: estrutura vazia, sem linha, sem tela (preparação).
- Políticas: perfil público legível por autenticado; follows legíveis pelos envolvidos e
  contagem exposta por função; posts legíveis se `profiles.is_public` **e** `share_activity`,
  ou se quem lê é o dono; `playlists` com `is_public` legível + `playlist_tracks` da playlist
  pública; escrita sempre do dono.
- Funções `SECURITY DEFINER` (search_path fixo): `social_contagens(ids)`,
  `social_top_tracks(dias, limite)` (dedup 30 s, mínimo de ouvintes distintos),
  `social_sugestoes(limite)` (2º grau + overlação de playlists públicas, com motivo).

Validação: rodar as consultas de verificação com `set_config('request.jwt.claims', …)` +
`set local role authenticated` dentro de transação com `rollback`, provando que um usuário
não lê histórico alheio, não edita post alheio e não se auto-concede tag.

### Etapa 3 — Perfis, privacidade e tags

Arquivos: `app/src/main/python/social.py` (novo), rotas em `bot.py`
(`/api/social/eu`, `/api/social/perfil/{handle}`, `/api/social/privacidade`,
`/api/admin/tags`), `assets/bot-musica/painel.html` (card "Meu perfil social" em `cfg`,
painel `#tab-perfil`), `js/painel.js`, `css/painel.css`, `tests/test_social_perfil.py`.

Validação: handle exibido com badge, bio, contadores reais, perfil privado invisível para
terceiros; tag só aparece se concedida; nenhuma tag "PREMIUM" exibida como ativa.

### Etapa 4 — Descoberta (pessoas)

Rotas `/api/social/pessoas?q=`, `/api/social/sugestoes`, `/api/social/seguir`,
`/api/social/deixar`. UI: painel `#tab-social` com busca, lista e botão seguir otimista com
rollback em erro. Validação: contadores batem com `count(*)`, seguir a si mesmo é rejeitado,
recomendação nunca repete nem sugere o próprio usuário.

### Etapa 5 — Feed

Rotas `/api/social/feed?aba=seguindo|voce|alta&antes=`, `/api/social/publicar`
(estação atual), `/api/social/publicacoes/{id}` (delete do dono). Compartilhamento explícito:
sem `share_activity`, o botão "Compartilhar o que estou ouvindo" fica desligado e explica.
Validação: post de usuário privado não aparece para terceiros; apagar post é do dono;
paginação por cursor não repete nem pula item.

### Etapa 6 — Playlists sociais

Rotas `/api/social/playlist/{id}` (ler pública), `/api/social/publicar-playlist`,
`/api/social/salvar-playlist` (cria playlist local via caminho existente, deduplicando por
`track_key`), `/api/social/despublicar`. UI: botão "Publicar" na playlist do usuário,
"Salvar" e "Compartilhar" na playlist alheia.
Validação: salvar duas vezes não duplica faixas; playlist privada responde 403; playlist
apagada na origem mostra "indisponível" em vez de erro cru.

### Etapa 7 — Em alta

Rota `/api/social/em-alta` (faixas, playlists públicas, artistas) usando
`social_top_tracks`, com janela de 30 dias, dedup e mínimo de ouvintes distintos.
Validação: número exibido = número da consulta SQL; abaixo do mínimo, estado "ainda em
formação" com o critério escrito na tela.

### Etapa 8 — Integração e não regressão

Suíte inteira (306 + novos), testes de RLS, harness HTML em `.agent_tmp/` para as telas
novas em 320/380/412 px, revisão de login/logout, fila, downloads, playlists e atualização.
Build `assembleRelease`, APK 2.7.0 e publicação com `ferramentas/publicar.py`.

---

## 5. Decisões que preciso do responsável antes da Etapa 2

1. **Handle (@):** derivar de `display_name` na migração (com sufixo nos duplicados) e manter
   imutável, ou deixar o usuário escolher uma vez? Sugiro: derivar agora, editável 1x depois.
2. **Perfil público por padrão?** Sugiro **não** (privado até o usuário abrir). O feed só
   mostra quem ativou "perfil público" + "compartilhar atividade".
3. **Compartilhar escuta:** só por ação explícita ("Compartilhar o que estou ouvindo") ou
   também automático (uma publicação por faixa, com opt-in)? Sugiro só explícito na 1ª versão.
4. **Foto de perfil:** manter iniciais nesta fase (sem upload) ou já criar bucket no Storage
   (SQL em `storage.buckets` + políticas)? Sugiro iniciais agora, foto depois.
5. **Barra inferior:** 6º item "Social" (com ajuste de espaçamento) ou cartão "Social" no topo
   do Início abrindo um painel próprio? Sugiro 6º item, com teste em 320 px.
