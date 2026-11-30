-- Convites de uso único do VYBE
--
-- Rode este arquivo no SQL Editor do Supabase (projeto fpqzxqkgkpkbykfceihb).
-- São seis comandos curtos: tabela, RLS, três políticas e o papel de administrador.
-- Não há funções PL/pgSQL: o consumo do código é um UPDATE atômico feito pela Edge
-- Function direto na tabela, então basta a tabela existir para o cadastro funcionar.

create table if not exists public.convites (
  codigo      text primary key,
  criado_por  uuid not null references auth.users (id) on delete cascade,
  criado_em   timestamptz not null default now(),
  usado_por   uuid references auth.users (id) on delete set null,
  usado_em    timestamptz,
  expira_em   timestamptz,
  nota        text
);

create index if not exists convites_criado_por_idx on public.convites (criado_por, criado_em desc);

alter table public.convites enable row level security;

-- Só conta com app_metadata.role = "admin" lista, cria e apaga convites.
drop policy if exists convites_admin_select on public.convites;
create policy convites_admin_select on public.convites for select to authenticated
  using ((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin');

drop policy if exists convites_admin_insert on public.convites;
create policy convites_admin_insert on public.convites for insert to authenticated
  with check ((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin' and criado_por = auth.uid());

-- Convite já usado também pode ser apagado (o app oferece "Apagar usados").
drop policy if exists convites_admin_delete on public.convites;
create policy convites_admin_delete on public.convites for delete to authenticated
  using ((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin');

-- Marque a sua conta como administradora (troque o e-mail, se preciso).
-- O papel entra no token no próximo login: no app, saia e entre de novo.
update auth.users
   set raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb) || '{"role":"admin"}'::jsonb
 where lower(email) = lower('casghrgamer@gmail.com');

-- Conferência: deve listar seu e-mail com papel "admin".
select email, raw_app_meta_data->>'role' as papel from auth.users;
