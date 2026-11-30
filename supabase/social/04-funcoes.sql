-- Etapa 2 do Social: funções de leitura agregada.
-- Todas são SECURITY DEFINER com search_path vazio: rodam com privilégio do dono,
-- então devolvem só o agregado (contagem/ranking) e nunca linha de histórico alheio.

-- Um perfil pode ser visto? Público, eu mesmo ou admin.
create or replace function public.perfil_visivel(p_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $fn$
  select exists (
    select 1 from public.profiles p
     where p.id = p_id
       and (p.is_public or p.id = auth.uid() or public.eh_admin())
  );
$fn$;

-- ---------------------------------------------------------------- contadores
create or replace function public.social_contagens(p_ids uuid[])
returns table (user_id uuid, seguidores bigint, seguindo bigint, publicacoes bigint)
language sql
stable
security definer
set search_path = ''
as $fn$
  select p.id,
         (select count(*) from public.user_follows f where f.followee = p.id),
         (select count(*) from public.user_follows f where f.follower = p.id),
         (select count(*) from public.social_posts s where s.user_id = p.id)
    from public.profiles p
   where p.id = any(p_ids)
     and (p.is_public or p.id = auth.uid() or public.eh_admin());
$fn$;

-- ---------------------------------------------------------------- em alta
-- Critério (documentado na tela e no LEIA-ME):
--   janela de p_dias; uma escuta por faixa por usuário por dia (evita loop);
--   "ouvintes" = usuários distintos; mínimo de p_min_ouvintes contas diferentes.
create or replace function public.social_top_tracks(p_dias int default 30, p_limite int default 20,
                                                    p_min_ouvintes int default 2)
returns table (track_key text, title text, artist text, artwork_url text,
               ouvintes bigint, escutas bigint)
language sql
stable
security definer
set search_path = ''
as $fn$
  with base as (
    select h.track_key,
           h.title,
           h.artist,
           h.artwork_url,
           h.user_id,
           count(distinct date_trunc('day', coalesce(h.played_at, now()))) as dias
      from public.play_history h
     where h.track_key is not null
       and coalesce(h.played_at, now()) >= now() - make_interval(days => greatest(coalesce(p_dias, 30), 1))
     group by 1, 2, 3, 4, 5
  )
  select b.track_key,
         max(b.title)       as title,
         max(b.artist)      as artist,
         max(b.artwork_url) as artwork_url,
         count(distinct b.user_id) as ouvintes,
         sum(b.dias)               as escutas
    from base b
   group by b.track_key
  having count(distinct b.user_id) >= greatest(coalesce(p_min_ouvintes, 1), 1)
   order by ouvintes desc, escutas desc, b.track_key
   limit greatest(coalesce(p_limite, 20), 1);
$fn$;

create or replace function public.social_top_artistas(p_dias int default 30, p_limite int default 10,
                                                      p_min_ouvintes int default 2)
returns table (artista text, ouvintes bigint, faixas bigint, escutas bigint)
language sql
stable
security definer
set search_path = ''
as $fn$
  with base as (
    select lower(btrim(h.artist)) as chave,
           max(btrim(h.artist))   as nome,
           h.user_id,
           count(distinct h.track_key) as faixas,
           count(distinct (h.track_key, date_trunc('day', coalesce(h.played_at, now())))) as dias
      from public.play_history h
     where h.artist is not null and btrim(h.artist) <> ''
       and coalesce(h.played_at, now()) >= now() - make_interval(days => greatest(coalesce(p_dias, 30), 1))
     group by 1, 3
  )
  select max(nome), count(distinct user_id), max(faixas), sum(dias)
    from base
   group by chave
  having count(distinct user_id) >= greatest(coalesce(p_min_ouvintes, 1), 1)
   order by 2 desc, 4 desc, 1
   limit greatest(coalesce(p_limite, 10), 1);
$fn$;

-- ---------------------------------------------------------------- sugestões
-- Só dados públicos: 2º grau (quem é seguido por quem eu sigo) e faixas que os
-- outros publicaram e que estão nos meus favoritos. Devolve motivo, nunca histórico.
create or replace function public.social_sugestoes(p_limite int default 10)
returns table (user_id uuid, motivo text, peso bigint)
language sql
stable
security definer
set search_path = ''
as $fn$
  with eu as (select auth.uid() as uid),
  seguidos as (
    select f.followee from public.user_follows f, eu where f.follower = eu.uid
  ),
  segundo_grau as (
    select f.followee as uid, count(*) as peso
      from public.user_follows f, seguidos s, eu
     where f.follower = s.followee
       and f.followee <> eu.uid
       and public.perfil_visivel(f.followee)
       and not exists (select 1 from public.user_follows x, eu
                        where x.follower = eu.uid and x.followee = f.followee)
     group by f.followee
  ),
  gosto_comum as (
    select sp.user_id as uid, count(distinct sp.track_key) as peso
      from public.social_posts sp, eu
     where sp.kind = 'track'
       and sp.user_id <> eu.uid
       and public.perfil_visivel(sp.user_id)
       and exists (select 1 from public.favorites fav, eu
                    where fav.user_id = eu.uid and fav.track_key = sp.track_key)
       and not exists (select 1 from public.user_follows x, eu
                        where x.follower = eu.uid and x.followee = sp.user_id)
     group by sp.user_id
  ),
  juntos as (
    select s.uid, 'seguido por quem você segue'::text as motivo, s.peso from segundo_grau s
    union all
    select g.uid, 'também curte o que você curte'::text, g.peso
      from gosto_comum g
     where not exists (select 1 from segundo_grau s2 where s2.uid = g.uid)
  )
  select j.uid, j.motivo, j.peso
    from juntos j
   where j.uid <> (select uid from eu)
   order by j.peso desc, j.uid
   limit greatest(coalesce(p_limite, 10), 1);
$fn$;

-- ---------------------------------------------------------------- permissões
revoke all on function public.perfil_visivel(uuid) from anon, public;
revoke all on function public.social_contagens(uuid[]) from anon, public;
revoke all on function public.social_top_tracks(int, int, int) from anon, public;
revoke all on function public.social_top_artistas(int, int, int) from anon, public;
revoke all on function public.social_sugestoes(int) from anon, public;

grant execute on function public.perfil_visivel(uuid) to authenticated;
grant execute on function public.social_contagens(uuid[]) to authenticated;
grant execute on function public.social_top_tracks(int, int, int) to authenticated;
grant execute on function public.social_top_artistas(int, int, int) to authenticated;
grant execute on function public.social_sugestoes(int) to authenticated;

-- ---------------------------------------------------------------- índices de leitura
create index if not exists play_history_tempo_idx on public.play_history (played_at desc);
create index if not exists play_history_faixa_idx on public.play_history (track_key);
