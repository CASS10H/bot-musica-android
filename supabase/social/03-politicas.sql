-- Etapa 2 do Social: RLS.
-- Regra geral: cada dono escreve o que é seu; leitura pública só do que o dono
-- marcou como público. Histórico de escuta continua privado.

-- ---------------------------------------------------------------- perfis
drop policy if exists perfis_publicos on public.profiles;
create policy perfis_publicos on public.profiles
  for select to authenticated
  using (is_public = true);

-- ---------------------------------------------------------------- seguir
drop policy if exists follows_envolvidos on public.user_follows;
create policy follows_envolvidos on public.user_follows
  for select to authenticated
  using (follower = auth.uid() or followee = auth.uid() or public.eh_admin());

drop policy if exists follows_seguir on public.user_follows;
create policy follows_seguir on public.user_follows
  for insert to authenticated
  with check (
    follower = auth.uid()
    and followee <> auth.uid()
    and public.perfil_visivel(followee)
  );

drop policy if exists follows_deixar on public.user_follows;
create policy follows_deixar on public.user_follows
  for delete to authenticated
  using (follower = auth.uid());

-- ---------------------------------------------------------------- publicações
drop policy if exists posts_visiveis on public.social_posts;
create policy posts_visiveis on public.social_posts
  for select to authenticated
  using (
    user_id = auth.uid()
    or public.eh_admin()
    or (
      public.perfil_visivel(user_id)
      and (
        -- faixa: exige o consentimento de "compartilhar atividade"
        (kind = 'track' and exists (select 1 from public.profiles p
                                     where p.id = social_posts.user_id and p.share_activity))
        -- playlist: é conteúdo publicado, basta continuar pública
        or (kind = 'playlist' and exists (select 1 from public.playlists pl
                                           where pl.id = social_posts.playlist_id and pl.is_public))
      )
    )
  );

drop policy if exists posts_publicar on public.social_posts;
create policy posts_publicar on public.social_posts
  for insert to authenticated
  with check (
    user_id = auth.uid()
    and (
      (kind = 'track' and exists (select 1 from public.profiles p
                                   where p.id = auth.uid() and p.share_activity))
      or (kind = 'playlist' and exists (select 1 from public.playlists pl
                                         where pl.id = social_posts.playlist_id
                                           and pl.user_id = auth.uid()
                                           and pl.is_public))
    )
  );

drop policy if exists posts_apagar on public.social_posts;
create policy posts_apagar on public.social_posts
  for delete to authenticated
  using (user_id = auth.uid() or public.eh_admin());

-- ---------------------------------------------------------------- playlists públicas
drop policy if exists playlists_publicas on public.playlists;
create policy playlists_publicas on public.playlists
  for select to authenticated
  using (is_public = true);

drop policy if exists tracks_de_playlist_publica on public.playlist_tracks;
create policy tracks_de_playlist_publica on public.playlist_tracks
  for select to authenticated
  using (exists (select 1 from public.playlists p
                  where p.id = playlist_tracks.playlist_id and p.is_public));

-- ---------------------------------------------------------------- tags
drop policy if exists member_tags_leitura on public.member_tags;
create policy member_tags_leitura on public.member_tags
  for select to authenticated
  using (true);

drop policy if exists member_tags_admin on public.member_tags;
create policy member_tags_admin on public.member_tags
  for all to authenticated
  using (public.eh_admin())
  with check (public.eh_admin());

drop policy if exists user_tags_visiveis on public.user_tags;
create policy user_tags_visiveis on public.user_tags
  for select to authenticated
  using (
    revoked_at is null
    and (user_id = auth.uid() or public.eh_admin() or public.perfil_visivel(user_id))
  );

-- Conceder tag é ato administrativo: o próprio usuário nunca escreve na sua linha.
drop policy if exists user_tags_admin_concede on public.user_tags;
create policy user_tags_admin_concede on public.user_tags
  for insert to authenticated
  with check (
    public.eh_admin()
    and granted_by = auth.uid()
    and exists (select 1 from public.member_tags t
                 where t.codigo = user_tags.tag and t.concedivel)
  );

drop policy if exists user_tags_admin_revoga on public.user_tags;
create policy user_tags_admin_revoga on public.user_tags
  for update to authenticated
  using (public.eh_admin())
  with check (public.eh_admin() and revoked_by = auth.uid());

drop policy if exists user_tags_admin_apaga on public.user_tags;
create policy user_tags_admin_apaga on public.user_tags
  for delete to authenticated
  using (public.eh_admin());

-- ---------------------------------------------------------------- planos
drop policy if exists member_plans_leitura on public.member_plans;
create policy member_plans_leitura on public.member_plans
  for select to authenticated
  using (true);

drop policy if exists member_plans_admin on public.member_plans;
create policy member_plans_admin on public.member_plans
  for all to authenticated
  using (public.eh_admin())
  with check (public.eh_admin());

drop policy if exists memberships_dono on public.user_memberships;
create policy memberships_dono on public.user_memberships
  for select to authenticated
  using (user_id = auth.uid() or public.eh_admin());
