# VYBE 4.0 — Auditoria e Baseline (Etapa 1)

> Gerado automaticamente a partir do código atual. Este documento é a base da Etapa 1 do `.agents_tmp/PLAN.md`.

## 1. Estado atual

- Versão em `version.json`: **1.0** (code 1)
- `painel.html`: 1132 linhas · `js/painel.js`: 2840 linhas · `js/social.js`: 895 linhas
- Folhas carregadas hoje (ordem): `painel.css` → `vybe-3-7.css` → `vybe-3-8.css` → `vybe-4.css` → `vybe-3-compat.css`
- **Conflito no plano**: seções 1 e 2.5 pedem restaurar o design **2.6**; seções 3–5 pedem o Design System novo **VYBE 4.0 PULSO** (`vybe-4-0.css` como única folha). Decisão necessária antes da Etapa 2 (ver final).

## 2. Telas / painéis

- Painéis `tab-*` (16): `tab-arq`, `tab-bib`, `tab-cfg`, `tab-chat`, `tab-downloads`, `tab-fila`, `tab-imp`, `tab-mais`, `tab-ov`, `tab-perfil`, `tab-perfiledit`, `tab-pl`, `tab-plsocial`, `tab-search`, `tab-sis`, `tab-social`
- Telas especiais: `login`, `recuperar`, `diag`, `app`

## 3. Inventário de contrato (não pode mudar)

- **ids** no HTML: 504
- **atributos data-***: 20
- **classes** distintas (HTML + template literals): 358
- **ids referenciados no JS** (`$('#..')`/`getElementById`): 329
- **chaves de localStorage**: 9
- **endpoints** no backend: 144

### 3.1 Chaves de localStorage

`tm_auto_download`, `tm_live_mode`, `tm_palette`, `tm_spotdl_auto`, `vybe_`, `vybe_aviso_versao`, `vybe_eq`, `vybe_nav`, `vybe_offline_mode`

### 3.2 Endpoints (bot.py)

<details><summary>ver lista</summary>

- `GET /health`
- `POST /api/auth/supabase`
- `POST /api/conta/entrar`
- `POST /api/conta/registrar`
- `POST /api/conta/recuperar`
- `POST /api/conta/redefinir`
- `POST /api/conta/sair`
- `GET /api/conta/token`
- `GET /api/conta/sessao`
- `GET /api/conta/convites`
- `POST /api/conta/convites`
- `POST /api/conta/convites/usados/apagar`
- `POST /api/conta/convites/{codigo}/apagar`
- `POST /api/supabase/sync`
- `POST /api/remoto`
- `GET /api/remoto`
- `GET /api/admin/usuarios`
- `GET /api/social/eu`
- `POST /api/social/eu`
- `GET /api/social/perfil/{handle}`
- `GET /api/social/pessoas`
- `GET /api/social/sugestoes`
- `GET /api/social/seguindo`
- `POST /api/social/seguir`
- `POST /api/social/deixar`
- `GET /api/social/feed`
- `POST /api/social/publicar`
- `DELETE /api/social/publicacoes/{post_id}`
- `GET /api/social/minhas-playlists`
- `POST /api/social/publicar-playlist`
- `GET /api/social/playlist/{playlist_id}`
- `POST /api/social/salvar-playlist`
- `GET /api/social/em-alta`
- `POST /api/social/tocar`
- `GET /api/social/tags`
- `POST /api/admin/tags`
- `DELETE /api/admin/tags/{tag}/{handle}`
- `GET /api/playlists`
- `POST /api/playlists`
- `PUT /api/playlists/{playlist_id}`
- `DELETE /api/playlists/{playlist_id}`
- `POST /api/playlists/{playlist_id}/tracks`
- `POST /api/playlists/{playlist_id}/tracks/externo`
- `POST /api/spotify/playlist`
- `DELETE /api/playlists/{playlist_id}/tracks/{track_id}`
- `PATCH /api/faixas/{vid}`
- `POST /api/faixas/{vid}/feedback`
- `POST /api/playlists/{playlist_id}/duplicados/remover`
- `GET /api/playlists/{playlist_id}/tracks`
- `POST /api/playlists/{playlist_id}/play`
- `POST /api/playlist-modes`
- `POST /api/tocar`
- `POST /api/anterior`
- `POST /api/registrar`
- `POST /api/entrar`
- `POST /api/sair`
- `GET /api/eu`
- `POST /api/perfil/nome`
- `POST /api/config`
- `GET /api/diagnostico`
- `GET /api/diagnostico/log`
- `GET /`
- `GET /css/{nome}`
- `GET /js/{nome}`
- `GET /fonts/{nome}`
- `GET /manifest.webmanifest`
- `GET /icons/{nome}`
- `GET /chat`
- `GET /api/eventos`
- `GET /overlay/{token}`
- `GET /overlay/{token}/{vista}`
- `GET /api/overlay/{token}`
- `GET /api/overlay-musicas/{token}`
- `GET /api/overlay-musicas/{token}/stream`
- `GET /api/overlay-musicas-config`
- `POST /api/overlay-musicas-config`
- `GET /api/overlay-config`
- `POST /api/overlay-config`
- `GET /api/stats`
- `POST /api/posicao`
- `GET /api/spotdl/status`
- `POST /api/spotdl/metadata`
- `GET /api/commons/status`
- `POST /api/commons/buscar`
- `POST /api/download/commons/iniciar`
- `POST /api/download/iniciar`
- `GET /api/download/status/{token}`
- `POST /api/download/cancelar/{token}`
- `GET /dl/{token}`
- `POST /dl/{token}/fim`
- `GET /api/cofre`
- `GET /api/cache`
- `POST /api/cache/limpar`
- `GET /api/estado`
- `GET /api/atualizacao`
- `GET /api/atualizacao/progresso`
- `POST /api/atualizacao/baixar`
- `POST /api/atualizacao/cancelar`
- `POST /api/offline-mode`
- `POST /api/buscar`
- `GET /api/offline/status`
- `POST /api/catalogo/buscar`
- `POST /api/catalogo/detalhe`
- `POST /api/catalogo/tocar`
- `POST /api/catalogo/enfileirar`
- `POST /api/catalogo/faixa`
- `POST /api/add`
- `POST /api/pular`
- `POST /api/pausa`
- `POST /api/volume`
- `POST /api/autoplay`
- `POST /api/fila/proxima`
- `POST /api/fila/embaralhar`
- `POST /api/fila/mover`
- `POST /api/fila/reordenar`
- `POST /api/fila/retentar`
- `POST /api/fila/descartar`
- `POST /api/velocidade`
- `POST /api/soneca`
- `POST /api/remover`
- `POST /api/limpar`
- `POST /api/terminou`
- `GET /api/recomendacoes`
- `GET /api/radio`
- `GET /api/descobertas`
- `GET /api/downloads`
- `DELETE /api/downloads`
- `DELETE /api/downloads/{vid}`
- `GET /api/stats/semana`
- `GET /api/stats/resumo`
- `POST /api/backup`
- `GET /api/backups`
- `GET /api/conta/dados`
- `POST /api/conta/exclusao/pedir`
- `DELETE /api/conta/exclusao`
- `GET /api/backup/arquivo/{nome}`
- `POST /api/backup/restaurar`
- `GET /api/downloads/espaco`
- `GET /api/downloads/integridade`
- `POST /api/downloads/limpar`
- `GET /api/biblioteca`
- `POST /api/usar`
- `POST /api/fav`
- `POST /api/importar`

</details>

### 3.3 ids do HTML

<details><summary>ver lista completa</summary>

`TikMusicFilesFallback`, `ap_anim`, `ap_fonte`, `ap_icones`, `ap_nav`, `ap_player`, `ap_reset`, `ap_st`, `ap_tema`, `aparencia-card`, `app`, `arq`, `atual`, `au`, `auto`, `auto-download`, `automatic-mixes`, `backup-arquivo`, `backup-card`, `backup-criar`, `backup-escolher`, `backup-lista`, `backup-status`, `bcache`, `bcfg`, `bconv-5`, `bconv-atualizar`, `bconv-gerar`, `bconv-limpar`, `bcriar`, `bdl`, `bentrar`, `bexp_lib`, `bimp`, `bimp_spotify`, `bliberar`, `blimpar`, `bnome`, `bom`, `bomcopy`, `bomdemo`, `bomreset`, `bov`, `bpause`, `bpl_create`, `bpl_download_all`, `bpl_menu_add`, `bpl_menu_cover`, `bpl_menu_del`, `bpl_menu_dup`, `bpl_menu_export`, `bpl_menu_export_links`, `bpl_menu_export_m3u`, `bpl_menu_rename`, `bpl_menu_spotify`, `bpl_menu_toggle`, `bpl_play`, `bpl_repeat`, `bpl_shuffle`, `bq`, `bsair`, `bskip`, `c_bloq`, `c_dur`, `c_mods`, `c_nome`, `c_ovl`, `c_pp`, `c_st`, `c_tiktok`, `c_votos`, `cache_info`, `cat-addall`, `cat-close`, `cat-cv`, `cat-info`, `cat-kicker`, `cat-play`, `cat-sheet`, `cat-sub`, `cat-title`, `cat-tracks`, `cfg-abrir-perfil`, `cfg-eu-avatar`, `cfg-eu-handle`, `cfg-eu-nome`, `cofre-status`, `commons-service-state`, `con`, `conexao-aviso`, `conta-card`, `conv-lista`, `conv-msg`, `conv-validade`, `convite_wrap`, `convites-card`, `dados-baixar`, `dados-cancelar`, `dados-codigo`, `dados-confirmar`, `dados-excluir`, `dados-exclusao`, `dados-exclusao-aviso`, `dados-status`, `desc-refresh`, `descobertas`, `diag`, `diag_atualizar`, `diag_exp`, `diag_fechar`, `diag_pre`, `downloads-cache-summary`, `downloads-check`, `downloads-check-txt`, `downloads-delete-all`, `downloads-espaco-card`, `downloads-limpar-lixo`, `downloads-list`, `downloads-more`, `downloads-more-wrap`, `downloads-refresh`, `downloads-summary`, `downloads-verificar`, `dz`, `dzn`, `escuta-barras`, `escuta-card`, `escuta-total`, `espaco-artistas`, `espaco-barras`, `espaco-maiores`, `espaco-maiores-box`, `espaco-total`, `fchat`, `ftray`, `ftray-back`, `ftray-close`, `ftray-descartar`, `ftray-falhas`, `ftray-falhas-txt`, `ftray-list`, `ftray-retentar`, `ftray-shuffle`, `ftray-sub`, `ftray-title`, `home-greet`, `home-shortcuts`, `i-arrow-left`, `i-cfg`, `i-chat`, `i-check`, `i-chevron`, `i-clock`, `i-copy`, `i-crown`, `i-disc`, `i-download`, `i-edit`, `i-eye`, `i-fire`, `i-flask`, `i-globe`, `i-heart`, `i-key`, `i-lib`, `i-list`, `i-lock`, `i-mail`, `i-minus`, `i-out`, `i-pause`, `i-play`, `i-plus`, `i-prev`, `i-repeat`, `i-repeat-one`, `i-search`, `i-share`, `i-shield`, `i-shuffle`, `i-skip`, `i-sys`, `i-tag`, `i-ticket`, `i-trash`, `i-up`, `i-user`, `i-users`, `i-vol`, `i-x`, `imp_spotify_link`, `imp_spotify_nome`, `imp_spotify_st`, `impb`, `impst`, `l_conv`, `l_email`, `l_err`, `l_hint`, `l_nome`, `l_senha`, `lib`, `liberar`, `library-playlists-card`, `library-tracks-card`, `library-tracks-title`, `live-mode`, `live-moderation`, `live-requests`, `live-settings`, `login`, `mixes-card`, `nome`, `nome_st`, `o_auto_ocultar`, `o_avatares`, `o_capas`, `o_cor1`, `o_cor2`, `o_escala`, `o_escala_v`, `o_espaco`, `o_espaco_v`, `o_estilo`, `o_margem`, `o_margem_v`, `o_max`, `o_max_v`, `o_pedido`, `o_posicao`, `o_st`, `o_tempo`, `o_vel`, `o_vel_v`, `offline-card`, `offline-detalhe`, `offline-mode`, `offline-recarregar`, `offline-resumo`, `offline-sincronizar`, `om_anim`, `om_capa`, `om_capa_v`, `om_card`, `om_cor_artista`, `om_cor_pedido`, `om_cor_tempo`, `om_cor_titulo`, `om_espaco`, `om_espaco_v`, `om_fonte`, `om_m_artistas`, `om_m_barra`, `om_m_capas`, `om_m_eq`, `om_m_inicio`, `om_m_pedido`, `om_m_tempo`, `om_margem`, `om_margem_v`, `om_max`, `om_max_v`, `om_pers`, `om_pos_x`, `om_pos_x_v`, `om_pos_y`, `om_pos_y_v`, `om_posicao`, `om_raio`, `om_raio_v`, `om_res`, `om_sombra`, `om_st`, `om_t_entrada`, `om_t_entrada_v`, `om_t_saida`, `om_t_saida_v`, `om_tam_info`, `om_tam_info_v`, `om_tam_titulo`, `om_tam_titulo_v`, `om_url`, `om_vel`, `om_vel_v`, `ompv`, `ompvbox`, `open-downloads`, `ovpv`, `palette-select`, `pbar`, `pcv`, `pe-av`, `pe-bio-conta`, `pe-foto-grupo`, `pe-handle`, `pe-handle-dica`, `pe-nome`, `pe-voltar`, `pe_nome`, `perfil-acoes`, `perfil-atividade`, `perfil-atividade-nota`, `perfil-av`, `perfil-bio`, `perfil-carregando`, `perfil-conta-pls`, `perfil-conta-posts`, `perfil-handle`, `perfil-lista`, `perfil-nome`, `perfil-nums`, `perfil-playlists`, `perfil-sec-atividade`, `perfil-sec-playlists`, `perfil-tags`, `perfil-voltar-rotulo`, `pl-create-form`, `pl-hero-cover`, `pl-hero-meta`, `pl-hero-name`, `pl_add_web`, `pl_controls`, `pl_import_name`, `pl_list`, `pl_menu`, `pl_name`, `pl_rename_cancel`, `pl_rename_form`, `pl_rename_nome`, `pl_spotify_cancel`, `pl_spotify_form`, `pl_spotify_link`, `pl_spotify_status`, `pl_tracks`, `player`, `playlist-add-mode-head`, `playlist-add-mode-title`, `playlist-cover-picker`, `plbg`, `plsocial-cover`, `plsocial-dono`, `plsocial-faixas`, `plsocial-meta`, `plsocial-nome`, `plsocial-salvar`, `plsocial-tocar`, `privacidade-card`, `ps-eq`, `ps-eq-sec`, `ps-soneca`, `ps-soneca-info`, `ps-vel`, `psheet`, `psheet-back`, `psheet-close`, `psheet-sub`, `psheet-title`, `pstx`, `q`, `qlib`, `rec-refresh`, `rec_abrir`, `rec_email`, `rec_enviar`, `rec_err`, `rec_err2`, `rec_fechar`, `rec_link`, `rec_passo1`, `rec_passo2`, `rec_redefinir`, `rec_senha`, `rec_senha2`, `rec_voltar`, `recommendations`, `recuperar`, `remoto-anterior`, `remoto-card`, `remoto-pause`, `remoto-play`, `remoto-pular`, `remoto-receber`, `remoto-status`, `res`, `search-filter-note`, `search-hint`, `search-title`, `shelf-playlists`, `shelf-recentes`, `sis-admin`, `sis-aparelhos`, `sis-sobre`, `smart-chips`, `social-alta`, `social-alta-artistas`, `social-alta-dica`, `social-alta-lista`, `social-busca`, `social-busca-dica`, `social-compose`, `social-compose-artista`, `social-compose-capa`, `social-compose-dica`, `social-compose-enviar`, `social-compose-rotulo`, `social-compose-texto`, `social-compose-titulo`, `social-eu-abrir`, `social-eu-avatar`, `social-eu-bio`, `social-eu-capa`, `social-eu-capa-dica`, `social-eu-capa-preview`, `social-eu-card`, `social-eu-foto`, `social-eu-foto-preview`, `social-eu-foto-remover`, `social-eu-foto-status`, `social-eu-handle`, `social-eu-handle-input`, `social-eu-nome`, `social-eu-numeros`, `social-eu-salvar`, `social-eu-status`, `social-eu-tags`, `social-feed`, `social-feed-lista`, `social-feed-mais`, `social-minhas`, `social-minhas-lista`, `social-pessoas`, `social-pessoas-lista`, `spotdl-auto`, `spotdl-identify-btn`, `spotdl-identify-card`, `spotdl-identify-results`, `spotdl-service-state`, `spotdl-track-url`, `stats-resumo`, `stats-tops`, `tab-arq`, `tab-bib`, `tab-cfg`, `tab-chat`, `tab-downloads`, `tab-fila`, `tab-imp`, `tab-mais`, `tab-ov`, `tab-perfil`, `tab-perfiledit`, `tab-pl`, `tab-plsocial`, `tab-search`, `tab-sis`, `tab-social`, `tcur`, `tdur`, `toasts`, `track_edit_artista`, `track_edit_cancel`, `track_edit_form`, `track_edit_titulo`, `txt`, `up_baixar`, `up_barra`, `up_barra_txt`, `up_barra_wrap`, `up_cancelar`, `up_lista`, `up_lista_box`, `up_notas`, `up_nova`, `up_nova_titulo`, `up_resumo`, `up_verificar`, `update-card`, `vfp-artist`, `vfp-bar`, `vfp-bg-a`, `vfp-bg-b`, `vfp-close`, `vfp-cover`, `vfp-current`, `vfp-download`, `vfp-duration`, `vfp-fav`, `vfp-more`, `vfp-next`, `vfp-play`, `vfp-prev`, `vfp-queue`, `vfp-seek`, `vfp-title`, `vmp-artist`, `vmp-cover`, `vmp-play`, `vmp-queue`, `vmp-title`, `vol`, `volv`, `vybe-about`, `vybe-fullplayer`, `vybe-mini-player`

</details>

### 3.4 data-*

`data-authmode`, `data-authmode-btn`, `data-capa-tema`, `data-copy`, `data-cor`, `data-dl`, `data-f`, `data-feed`, `data-grupo`, `data-library-view`, `data-live`, `data-mix`, `data-pe-opcao`, `data-perfil-sec`, `data-perfil-secao`, `data-search-filter`, `data-social`, `data-soneca`, `data-tab`, `data-vel`

## 4. Funções JS (superfície funcional)

- 233 funções/constantes nomeadas detectadas em `painel.js` + `social.js`.

## 5. Testes que leem CSS (a migrar, não apagar)

- `test_acessibilidade.py` → `painel.css`
- `test_design_25.py` → `painel.css`
- `test_downloads_config_211.py` → `painel.css`
- `test_inicio_busca_biblioteca_210.py` → `painel.css`
- `test_painel_22.py` → `painel.css`
- `test_player_aux_212.py` → `painel.css`
- `test_polimento_2121.py` → `painel.css`
- `test_redesign_213.py` → `painel.css`, `vybe-3-2.css`, `vybe-3-3.css`, `vybe-3-4.css`, `vybe-3-5.css`, `vybe-3-6.css`, `vybe-3-7.css`, `vybe-3-8.css`, `vybe-3-compat.css`, `vybe-3.css`, `vybe-4.css`
- `test_sistema_enxuto.py` → `painel.css`
- `test_social_28.py` → `painel.css`
- `test_social_29_redesign.py` → `painel.css`
- `test_social_foto_fundo.py` → `painel.css`

## 6. Baseline (executado agora)

- Suíte Python: **476 testes OK**.
- `node --check` em `js/*.js`: **OK** (2 arquivos).

## 7. Decisão pendente (bloqueia a Etapa 2)

O plano mistura dois alvos incompatíveis:

1. **Restaurar 2.6** — `painel.css` volta ao 2.6 + `vybe-2-6-compat.css` para telas novas; docs `VYBE-2.6-*`.
2. **VYBE 4.0 PULSO** — criar `css/vybe-4-0.css` do zero e carregá-la como única folha; docs `VYBE-4.0-*`; APK 4.0.0.

A Etapa 2 (trocar a cadeia de `<link>` por uma folha nova) é destrutiva: até a folha cobrir todas as telas, o app fica sem estilo. Por isso a troca só deve ocorrer quando houver paridade visual.

