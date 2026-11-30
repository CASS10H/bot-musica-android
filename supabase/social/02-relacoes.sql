-- Etapa 2 do Social: relações (seguir), publicações, tags e planos.
-- Idempotente.

-- ---------------------------------------------------------------- seguir
create table if not exists public.user_follows (
  follower uuid not null references auth.users(id) on delete cascade,
  followee uuid not null references auth.users(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (follower, followee),
  constraint nao_segue_a_si_mesmo check (follower <> followee)
);
create index if not exists user_follows_followee_idx on public.user_follows (followee, created_at desc);

-- ---------------------------------------------------------------- publicações
-- Uma linha por publicação. `track` = "compartilhar o que estou ouvindo" (só com
-- consentimento); `playlist` = playlist do próprio usuário publicada.
create table if not exists public.social_posts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  kind text not null check (kind in ('track', 'playlist')),
  track_key text,
  title text,
  artist text,
  artwork_url text,
  playlist_id uuid references public.playlists(id) on delete cascade,
  texto text,
  created_at timestamptz not null default now(),
  constraint social_posts_conteudo check (
    (kind = 'track' and track_key is not null)
    or (kind = 'playlist' and playlist_id is not null)
  )
);
create index if not exists social_posts_tempo_idx on public.social_posts (created_at desc, id desc);
create index if not exists social_posts_autor_idx on public.social_posts (user_id, created_at desc);
create index if not exists social_posts_faixa_idx on public.social_posts (track_key);

-- ---------------------------------------------------------------- tags
-- Catálogo fixo. `concedivel = false` = aparece documentado, mas ninguém concede por
-- enquanto (caso do PREMIUM: não existe assinatura).
create table if not exists public.member_tags (
  codigo text primary key,
  rotulo text not null,
  descricao text,
  ordem int not null default 0,
  concedivel boolean not null default true
);
insert into public.member_tags (codigo, rotulo, descricao, ordem, concedivel) values
  ('membro',    'MEMBRO',      'Conta registrada no VYBE',                 1, true),
  ('beta',      'BETA TESTER', 'Participante do programa de testes',       2, true),
  ('fundador',  'FUNDADOR',    'Participou da fase inicial do VYBE',       3, true),
  ('verificado','VERIFICADO',  'Identidade conferida pela equipe',         4, true),
  ('staff',     'STAFF',       'Equipe do VYBE',                           5, true),
  ('premium',   'PREMIUM',     'Reservado para uma futura assinatura',     6, false)
on conflict (codigo) do update
  set rotulo = excluded.rotulo, descricao = excluded.descricao,
      ordem = excluded.ordem, concedivel = excluded.concedivel;

-- Quem concedeu é obrigatório: sem isso não há rastro de auditoria.
create table if not exists public.user_tags (
  user_id uuid not null references auth.users(id) on delete cascade,
  tag text not null references public.member_tags(codigo) on delete cascade,
  granted_by uuid not null references auth.users(id) on delete set null,
  granted_at timestamptz not null default now(),
  motivo text,
  revoked_at timestamptz,
  revoked_by uuid references auth.users(id) on delete set null,
  primary key (user_id, tag)
);
create index if not exists user_tags_ativas_idx on public.user_tags (user_id) where revoked_at is null;

-- ---------------------------------------------------------------- planos (só estrutura)
-- Nenhuma linha em user_memberships: não existe cobrança nem assinatura ativa.
create table if not exists public.member_plans (
  codigo text primary key,
  rotulo text not null,
  descricao text,
  ativo boolean not null default false
);
insert into public.member_plans (codigo, rotulo, descricao, ativo) values
  ('gratuito', 'VYBE',         'Plano base, com todos os recursos atuais', true),
  ('premium',  'VYBE Premium', 'Ainda não disponível para contratação',   false)
on conflict (codigo) do nothing;

create table if not exists public.user_memberships (
  user_id uuid primary key references auth.users(id) on delete cascade,
  plan text not null references public.member_plans(codigo),
  status text not null default 'inativo' check (status in ('inativo', 'ativo', 'cancelado', 'expirado')),
  inicio date,
  fim date,
  origem text,
  atualizado_em timestamptz not null default now()
);
