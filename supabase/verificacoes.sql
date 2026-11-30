-- Conferências da seção 4 do LEIA-ME. Só leitura, pode rodar quantas vezes quiser.
select conrelid::regclass as tabela_filha, confdeltype,
       case confdeltype when 'c' then 'cascade' when 'a' then 'no action'
                        when 'r' then 'restrict' when 'n' then 'set null' else confdeltype::text end as efeito
from pg_constraint where confrelid = 'auth.users'::regclass order by 1;

select tablename, policyname, cmd
from pg_policies
where schemaname = 'public' and policyname like 'admin lê %'
order by 1;

select c.relname as tabela, c.relrowsecurity as rls_ligada
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
  and c.relname in ('profiles', 'playlists', 'play_history', 'devices', 'user_settings')
order by 1;

select email, raw_app_meta_data ->> 'role' as papel from auth.users order by created_at;
