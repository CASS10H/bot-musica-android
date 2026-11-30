-- Seção 4 do LEIA-ME num único bloco: papel admin + políticas de leitura + conferência.
-- SQL Editor → New query → colar tudo → Run. Pode rodar quantas vezes quiser (é idempotente).
--
-- Se o e-mail abaixo não for o seu, troque antes de rodar: a última consulta lista todas
-- as contas com o papel, então dá para conferir na saída.

-- 1) Sua conta vira administradora (o papel viaja no JWT: saia e entre de novo no app).
update auth.users
   set raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb) || '{"role":"admin"}'::jsonb
 where lower(email) = lower('casghrgamer@gmail.com');

-- 2) Leitura das contas pelo admin, só nas tabelas que existirem.
do $$
declare
  t text;
begin
  foreach t in array array['profiles', 'playlists', 'play_history', 'devices'] loop
    if to_regclass('public.' || t) is null then
      raise notice 'tabela % não existe, ignorada', t;
      continue;
    end if;
    execute format('drop policy if exists %I on public.%I', 'admin lê ' || t, t);
    execute format(
      'create policy %I on public.%I for select '
      'using ((auth.jwt() -> ''app_metadata'' ->> ''role'') = ''admin'')',
      'admin lê ' || t, t);
    raise notice 'política criada em %', t;
  end loop;
end $$;

-- 3) Conferência: quatro políticas e o seu e-mail com papel "admin".
select tablename, policyname from pg_policies
 where schemaname = 'public' and policyname like 'admin lê %'
 order by 1;

select email, raw_app_meta_data ->> 'role' as papel from auth.users order by created_at;
