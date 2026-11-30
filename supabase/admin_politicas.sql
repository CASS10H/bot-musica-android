-- Seção 4 do LEIA-ME: leitura das contas pelo administrador (Configurações > Sistema).
-- Rode de uma vez no SQL Editor ou com `python ferramentas/supabase_admin.py aplicar`.
-- Só cria a política nas tabelas que existirem: um `create policy` em tabela ausente
-- interromperia o resto do script.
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
