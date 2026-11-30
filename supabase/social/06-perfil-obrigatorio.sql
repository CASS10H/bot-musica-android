-- Perfis sem erro 23502: o @ (`profiles.handle`) é NOT NULL, não tem valor padrão e
-- era o único campo obrigatório que os dois caminhos de criação esqueciam.
--
-- Este arquivo conserta o banco para que nenhum cliente consiga repetir o erro:
--   1. `handle_livre()` escolhe um @ determinístico e único (nunca sorteio).
--   2. Trigger BEFORE INSERT preenche o @ (e os booleanos) quando o cliente omite.
--   3. `handle_new_user()` (trigger de auth.users) passa a criar o perfil completo,
--      lendo o nome de `display_name`, `name` ou do e-mail — antes mandava só
--      (id, display_name) e derrubava o cadastro inteiro.
--   4. UPDATE sem @ no corpo preserva o @ atual em vez de apagar.
--   5. Backfill: contas de auth.users que ficaram sem perfil ganham um.
--
-- Idempotente: pode rodar de novo. Não apaga linhas, não troca UUIDs, não mexe em RLS.
-- Aplicar no SQL Editor do Supabase (projeto TIKMUSIC).

-- ---------------------------------------------------------------- @ determinístico
create or replace function public.handle_livre(p_nome text, p_id uuid)
returns text
language plpgsql
security definer
set search_path to ''
as $fn$
declare
  base text;
  cand text;
  n int := 1;
begin
  base := public.normalizar_handle(p_nome);
  if base !~ '^[a-z0-9_.]{3,20}$' then
    base := 'user' || substr(replace(coalesce(p_id::text, ''), '-', ''), 1, 6);
  end if;
  if base !~ '^[a-z0-9_.]{3,20}$' then
    base := 'usuario';
  end if;
  cand := base;
  while exists (select 1 from public.profiles where lower(handle) = lower(cand)) loop
    n := n + 1;
    cand := left(base, 15) || '_' || n;
  end loop;
  return cand;
end $fn$;

-- ---------------------------------------------------------------- INSERT sem @
-- Antes das constraints: qualquer INSERT que chegue sem `handle` recebe um válido,
-- e os booleanos NOT NULL ganham o padrão mesmo se o cliente mandar NULL.
create or replace function public.perfil_handle_ausente()
returns trigger
language plpgsql
security definer
set search_path to ''
as $fn$
begin
  if new.handle is null or btrim(new.handle) = '' then
    new.handle := public.handle_livre(
      coalesce(nullif(btrim(new.display_name), ''), 'usuario'), new.id);
  else
    new.handle := public.normalizar_handle(new.handle);
  end if;
  new.is_public := coalesce(new.is_public, false);
  new.share_activity := coalesce(new.share_activity, false);
  new.handle_editado := coalesce(new.handle_editado, false);
  new.updated_at := coalesce(new.updated_at, now());
  return new;
end $fn$;

drop trigger if exists perfil_handle_ausente on public.profiles;
create trigger perfil_handle_ausente
  before insert on public.profiles
  for each row execute function public.perfil_handle_ausente();

-- ---------------------------------------------------------------- UPDATE preserva @
-- Mesmo contrato de antes (id/created_at imutáveis, @ trocável uma vez), mas um
-- UPDATE que não traga `handle` mantém o @ atual em vez de esbarrar no NOT NULL.
create or replace function public.profiles_handle_uma_vez()
returns trigger
language plpgsql
as $fn$
begin
  if new.id is distinct from old.id or new.created_at is distinct from old.created_at then
    raise exception 'id e created_at do perfil são imutáveis.' using errcode = '22023';
  end if;
  if new.handle is null or btrim(new.handle) = '' then
    new.handle := old.handle;
  end if;
  if new.handle is distinct from old.handle then
    new.handle := public.normalizar_handle(new.handle);
    if old.handle_editado then
      raise exception 'O @handle já foi alterado uma vez.' using errcode = '22023';
    end if;
    new.handle_editado := true;
  else
    new.handle_editado := old.handle_editado;
  end if;
  new.updated_at := now();
  return new;
end $fn$;

-- ---------------------------------------------------------------- cadastro
-- O trigger de auth.users criava o perfil com (id, display_name) apenas: 23502 em
-- `handle` e o cadastro inteiro falhava. Agora o perfil nasce completo; se o nome
-- do @ colidir (dois cadastros simultâneos com o mesmo nome), tenta de novo.
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path to ''
as $fn$
declare
  nome text;
  tentativa int := 0;
begin
  nome := coalesce(
    nullif(btrim(new.raw_user_meta_data ->> 'display_name'), ''),
    nullif(btrim(new.raw_user_meta_data ->> 'name'), ''),
    nullif(btrim(split_part(coalesce(new.email, ''), '@', 1)), ''),
    'usuario');

  loop
    tentativa := tentativa + 1;
    begin
      insert into public.profiles (id, display_name, handle)
      values (new.id, left(nome, 60), public.handle_livre(nome, new.id))
      on conflict (id) do nothing;
      exit;
    exception when unique_violation then
      if tentativa >= 3 then
        raise;
      end if;
    end;
  end loop;

  return new;
end $fn$;

do $$
begin
  if not exists (select 1 from pg_trigger
                 where tgname = 'on_auth_user_created'
                   and tgrelid = 'auth.users'::regclass) then
    create trigger on_auth_user_created
      after insert on auth.users
      for each row execute function public.handle_new_user();
  end if;
end $$;

-- ---------------------------------------------------------------- backfill
-- Contas que já existem em auth.users mas ficaram sem perfil (o cadastro falhava
-- antes de gravar). O @ vem de `handle_livre`, então respeita o índice único.
insert into public.profiles (id, display_name, handle)
select u.id,
       left(coalesce(
         nullif(btrim(u.raw_user_meta_data ->> 'display_name'), ''),
         nullif(btrim(u.raw_user_meta_data ->> 'name'), ''),
         nullif(btrim(split_part(coalesce(u.email, ''), '@', 1)), ''),
         'usuario'), 60),
       public.handle_livre(coalesce(
         nullif(btrim(u.raw_user_meta_data ->> 'display_name'), ''),
         nullif(btrim(u.raw_user_meta_data ->> 'name'), ''),
         nullif(btrim(split_part(coalesce(u.email, ''), '@', 1)), ''),
         'usuario'), u.id)
from auth.users u
left join public.profiles p on p.id = u.id
where p.id is null
order by u.created_at;

-- Perfis com @ em branco (o CHECK impede, mas o backfill é barato e idempotente).
update public.profiles set handle = public.handle_livre(display_name, id)
 where handle is null or btrim(handle) = '';

-- ---------------------------------------------------------------- conferência
-- Nenhuma linha pode aparecer aqui depois da migration:
--   select count(*) as sem_perfil from auth.users u
--     left join public.profiles p on p.id = u.id where p.id is null;
--   select lower(handle), count(*) from public.profiles
--     group by 1 having count(*) > 1;
