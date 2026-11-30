-- Etapa 2 do Social: identidade pública do perfil.
-- Idempotente: pode rodar de novo sem perder dados.
-- Aplicar com: supabase/LEIA-ME.md, seção "Social Music".

-- ---------------------------------------------------------------- normalização
-- 'João Vitor' -> 'joao_vitor'. Sem unaccent (que exigiria ouvintes em outra
-- schema): o translate cobre o Latin-1 que aparece em nome de gente.
create or replace function public.normalizar_handle(p_texto text)
returns text
language sql
immutable
as $fn$
  select case
    when length(v) >= 3 then left(v, 20)
    else 'user' || substr(md5(coalesce(p_texto, '')), 1, 6)
  end
  from (
    select trim(both '_' from regexp_replace(
             lower(translate(coalesce(p_texto, ''),
               'áàâãäåÁÀÂÃÄÅéèêëÉÈÊËíìîïÍÌÎÏóòôõöÓÒÔÕÖúùûüÚÙÛÜçÇñÑýÿÝ',
               'aaaaaaAAAAAAeeeeEEEEiiiiIIIIoooooOOOOOuuuuUUUUcCnNyyY')),
             '[^a-z0-9_.]+', '_', 'g')) as v
  ) s
$fn$;

-- ---------------------------------------------------------------- colunas
alter table public.profiles add column if not exists handle text;
alter table public.profiles add column if not exists bio text;
alter table public.profiles add column if not exists avatar_url text;
alter table public.profiles add column if not exists is_public boolean not null default false;
alter table public.profiles add column if not exists share_activity boolean not null default false;
alter table public.profiles add column if not exists handle_editado boolean not null default false;
alter table public.profiles add column if not exists updated_at timestamptz not null default now();

-- ---------------------------------------------------------------- backfill do @
-- Um handle por conta, derivado do nome; empate ganha sufixo _2, _3…
do $$
declare
  r record;
  base text;
  cand text;
  n int;
begin
  for r in select id, display_name from public.profiles
           where handle is null or btrim(handle) = '' order by created_at, id loop
    base := public.normalizar_handle(r.display_name);
    cand := base;
    n := 1;
    while exists (select 1 from public.profiles
                  where lower(handle) = lower(cand) and id <> r.id) loop
      n := n + 1;
      cand := left(base, 15) || '_' || n;
    end loop;
    update public.profiles set handle = cand where id = r.id;
  end loop;
end $$;

-- Todo mundo resolvido? Então handle passa a ser obrigatório.
update public.profiles set handle = public.normalizar_handle(display_name)
 where handle is null or btrim(handle) = '';
alter table public.profiles alter column handle set not null;

create unique index if not exists profiles_handle_key on public.profiles (lower(handle));

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'profiles_handle_formato') then
    alter table public.profiles
      add constraint profiles_handle_formato
      check (handle ~ '^[a-z0-9_.]{3,20}$') not valid;
    alter table public.profiles validate constraint profiles_handle_formato;
  end if;
end $$;

-- ---------------------------------------------------------------- edição única
-- O @ pode ser trocado uma vez; depois disso o banco recusa (o app só mostra o campo
-- quando `handle_editado` é falso). O nome de exibição continua livre.
create or replace function public.profiles_handle_uma_vez()
returns trigger
language plpgsql
as $fn$
begin
  if new.id is distinct from old.id or new.created_at is distinct from old.created_at then
    raise exception 'id e created_at do perfil são imutáveis.' using errcode = '22023';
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

drop trigger if exists profiles_handle_uma_vez on public.profiles;
create trigger profiles_handle_uma_vez
  before update on public.profiles
  for each row execute function public.profiles_handle_uma_vez();
