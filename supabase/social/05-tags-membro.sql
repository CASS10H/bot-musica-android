-- Etapa 2 do Social: MEMBRO é reconhecimento automático de cadastro.
-- Não é privilégio: qualquer conta registrada tem a tag, e o registro guarda de onde
-- ela veio (`motivo = 'cadastro'`, `granted_by` = a própria conta).

create or replace function public.perfil_ganha_membro()
returns trigger
language plpgsql
security definer
set search_path = ''
as $fn$
begin
  insert into public.user_tags (user_id, tag, granted_by, motivo)
  values (new.id, 'membro', new.id, 'cadastro')
  on conflict (user_id, tag) do nothing;
  return new;
end $fn$;

drop trigger if exists perfil_ganha_membro on public.profiles;
create trigger perfil_ganha_membro
  after insert on public.profiles
  for each row execute function public.perfil_ganha_membro();

-- Contas que já existiam.
insert into public.user_tags (user_id, tag, granted_by, motivo)
select p.id, 'membro', p.id, 'cadastro'
  from public.profiles p
 where not exists (select 1 from public.user_tags t
                    where t.user_id = p.id and t.tag = 'membro');
