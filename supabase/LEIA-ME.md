# Convites do VYBE (Supabase)

Duas partes, nesta ordem.

## 1. Banco (SQL Editor)

SQL Editor do projeto `fpqzxqkgkpkbykfceihb` → cole e rode `convites.sql`.
São comandos curtos e idempotentes:

1. `create table public.convites` (codigo, criado_por, criado_em, usado_por, usado_em, expira_em, nota);
2. `alter table … enable row level security`;
3. três políticas: só conta com `app_metadata.role = "admin"` lista, cria e apaga convites
   (inclusive os já usados — se você rodou uma versão antiga do arquivo, rode de novo
   para liberar o botão "Apagar usados" do app);
4. `update auth.users` marcando o seu e-mail como admin.

Não há funções PL/pgSQL: quem consome o código é a Edge Function, com um único
`UPDATE … WHERE usado_em IS NULL` (atômico — dois cadastros simultâneos, um só ganha).

O papel de admin viaja no JWT: **saia e entre de novo** no app para a tela
"Convites de acesso" aparecer em Configurações.

## 2. Edge Function (cadastro)

Dashboard → Edge Functions → `register-with-invite` → Code → apagar tudo → colar
`functions/register-with-invite/index.ts` → Deploy. Mantenha "Verify JWT" como está.

Ou pela CLI: `supabase functions deploy register-with-invite --project-ref fpqzxqkgkpkbykfceihb`.

O que a função faz:

1. normaliza o código (`ABCD-EFGH`);
2. reserva o código com um `UPDATE` condicional (não existe → 403, já usado → 403,
   expirado → 403) e não cria conta nesses casos;
3. cria o usuário com `auth.admin.createUser` (e-mail confirmado, `user_metadata.name`);
4. se a criação falhar, devolve o código (`usado_em = null`);
5. grava `usado_por` com o UUID do novo usuário.

Nunca coloque `service_role` no APK: ele só existe dentro da função.

## Como testar

1. No app, Configurações → Convites de acesso → Gerar convite.
2. Em outro aparelho (ou após "Sair"), criar conta com esse código → deve funcionar.
3. Repetir o mesmo código → "Código de convite inválido, já usado ou expirado."
4. A lista no app mostra o código riscado com a data de uso.

## Se precisar de um convite de emergência (sem o app)

```sql
insert into public.convites (codigo, criado_por)
select 'TESTE-1234', id from auth.users where lower(email) = lower('casghrgamer@gmail.com');
```

## Exclusão de convites usados

O app apaga convites usados por `DELETE /rest/v1/convites` com o token do administrador.
Se a política de exclusão tiver a condição `and usado_em is null`, o PostgREST responde
`200 []` e nada sai da tabela. Para liberar, rode só este trecho no SQL Editor:

```sql
drop policy if exists convites_admin_delete on public.convites;
create policy convites_admin_delete on public.convites for delete to authenticated
  using ((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin');
```

## Limpeza opcional (só depois de publicar a função nova)

```sql
drop function if exists public.resgatar_convite(text);
drop function if exists public.liberar_convite(text);
```

## 3. Edge Function (exclusão de conta — LGPD)

O botão "Excluir conta" do painel (Configurações → Meus dados) apaga tudo o que está no
aparelho e, quando a sessão tem token do Supabase, chama esta função para apagar a conta
na nuvem.

Dashboard → Edge Functions → `delete-account` → Code → colar
`functions/delete-account/index.ts` → Deploy. Ou pela CLI:
`supabase functions deploy delete-account --project-ref fpqzxqkgkpkbykfceihb`.

Ou pelo script do projeto, que faz a seção 3 e a 4 de uma vez (só precisa do Access Token
`sbp_…` no ambiente):

```
export SUPABASE_ACCESS_TOKEN=sbp_...
python ferramentas/supabase_admin.py tudo --email seu@email.com
```

A função usa o `service_role` só do lado do servidor, valida o JWT do próprio usuário
(`auth.getUser`) e apaga apenas aquela conta. Sem a função publicada, o app continua
apagando os dados locais e avisa que a conta na nuvem ainda não foi removida.

Para que a exclusão leve junto os dados das tabelas do app, as chaves estrangeiras para
`auth.users` precisam ser `on delete cascade` (é o padrão do `profiles`, `user_settings`,
`playlists` e `historico` criados pelo app). Confira com:

```sql
select conrelid::regclass as tabela, confdeltype
from pg_constraint where confrelid = 'auth.users'::regclass;
```

`confdeltype = 'c'` é cascade; `'a'` (no action) deixaria linhas órfãs.

## 4. Lista de contas no painel admin (opcional)

A fila entre aparelhos e o controle remoto **não precisam de tabela nova**: os dois viajam
dentro de `user_settings.settings` (chaves `fila_dispositivos` e `comando_remoto`), que já
existe e já tem RLS por conta.

Só a tela "Contas e uso" (Configurações → Sistema, visível para quem tem
`app_metadata.role = "admin"`) precisa de leitura das linhas de outras pessoas. Sem estas
políticas, o Supabase devolve apenas a sua conta e o painel avisa que a lista está curta:

O SQL também está em `supabase/admin_politicas.sql` — rode pelo SQL Editor ou com
`python ferramentas/supabase_admin.py aplicar`. Para colar de uma vez o papel admin e as
políticas, use `supabase/setup_admin.sql`. O bloco cria a política só nas tabelas que
existirem, para que um `create policy` em tabela ausente não interrompa o script no meio.
As tabelas são as mesmas que `/api/admin/usuarios` consulta: `profiles`, `playlists`,
`play_history` e `devices`.

```sql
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
```

Saída esperada: uma linha de `NOTICE` por tabela existente (e um aviso para as que não
existirem). Nada de `ERROR`: o bloco não interrompe no meio.

Depois de rodar, **saia e entre de novo no app**: o papel `admin` só chega na próxima
emissão do JWT.

As políticas são só de leitura: o administrador vê a lista, não edita dados de ninguém.

## Social Music (2.7.0)

Os arquivos de `supabase/social/` criam o que a aba Social usa. Rode **nesta ordem**:

| Arquivo | O que faz | Se já existir |
| --- | --- | --- |
| `01-perfis.sql` | `handle`, `bio`, `avatar_url`, `is_public`, `share_activity`, `handle_editado` em `profiles`; normalização do @; migração dos perfis antigos | idempotente (`add column if not exists`) |
| `02-relacoes.sql` | `user_follows`, `social_posts` e índices do feed | idempotente |
| `03-politicas.sql` | RLS em tudo: perfil privado só do dono, post só para quem segue e quando o autor publica | recria as políticas |
| `04-funcoes.sql` | contadores e rankings (`SECURITY DEFINER`, `search_path` fixo) | `create or replace` |
| `05-tags-membro.sql` | catálogo `member_tags` + `user_tags` (concessão só por admin) | `on conflict do nothing` |
| `06-perfil-obrigatorio.sql` | `handle` preenchido no INSERT (trigger), cadastro via `auth.users` criando o perfil completo e backfill de contas sem perfil | idempotente |

Conferência rápida depois de rodar:

```sql
select count(*) from public.profiles where handle is not null;          -- todos com @
select policyname, tablename, cmd from pg_policies
 where schemaname = 'public' and tablename like any (array['social_posts','user_follows','profiles']);
select * from public.member_tags order by codigo;                        -- 13 linhas
select count(*) from auth.users u left join public.profiles p on p.id = u.id
 where p.id is null;                                                      -- 0 sem perfil
select lower(handle), count(*) from public.profiles group by 1 having count(*) > 1;  -- vazio
```

Regras que a interface assume e o banco garante:

- `profiles.is_public = false` (padrão) esconde a pessoa da busca e impede segui-la.
- Publicação de faixa exige `share_activity = true`; de playlist exige `playlists.is_public`.
- Contadores e ranking vêm de função (`social_contagens`, `social_top_tracks`,
  `social_top_artistas`, `social_sugestoes`) — nenhum número é somado no cliente.
- Conceder tag é só para `app_metadata.role = 'admin'` (`eh_admin()`).
- `handle` é NOT NULL e sem valor padrão: quem cria o perfil manda o @ ou deixa o
  trigger `perfil_handle_ausente` gerar (`handle_livre`, determinístico e único).
  O erro `23502` nessa coluna é o que derrubava cadastro e sincronização.

O app **não** precisa de chave administrativa: todas as chamadas usam o JWT do usuário.
