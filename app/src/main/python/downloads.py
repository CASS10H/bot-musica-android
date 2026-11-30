"""Downloads MANUAIS do VYBE.

Regras:
- Nada aqui roda sozinho: um download só começa quando o usuário clica no botão de download.
- O arquivo fica numa pasta TEMPORÁRIA só até o Android copiá-lo para o local que o usuário
  escolheu (seletor de arquivos). Depois da entrega (ou de erro/cancelamento) ele é apagado.
- Sobras de downloads interrompidos são removidas ao iniciar o bot e depois de 1 hora.
- Este módulo não conhece FastAPI/Android: o bot.py só chama estas funções.
"""
import re
import secrets
import threading
import time
from pathlib import Path

TTL_SEGUNDOS = 3600          # arquivo pronto não entregue é apagado após 1 h
MAX_SIMULTANEOS = 2  # dois downloads por vez: playlist anda sem saturar RAM/rede
PADRAO_ID_NUMERICO = re.compile(r"[0-9]{1,20}")


class Cancelado(Exception):
    pass


def nome_seguro(texto, padrao="musica"):
    """Nome de arquivo válido no Android/Windows: sem / \\ : * ? " < > | nem controles."""
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", str(texto or ""))
    t = re.sub(r"\s+", " ", t).strip(" .")
    return (t[:120].strip(" .")) or padrao


class GerenciadorDownloads:
    def __init__(self, pasta, ydl_cls, opts_base, providers=None):
        self.pasta = Path(pasta)
        self.ydl_cls = ydl_cls
        self.opts_base = opts_base          # função: devolve dict de opções base do yt-dlp
        self.providers = dict(providers or {})
        self.jobs = {}
        self.lock = threading.Lock()
        self.sem = threading.Semaphore(MAX_SIMULTANEOS)
        self.pasta.mkdir(parents=True, exist_ok=True)

    # ---------- limpeza ----------
    def limpar_tudo(self):
        """Chamado ao iniciar: nada de downloads antigos sobra no armazenamento do app."""
        for p in self.pasta.glob("*"):
            try:
                p.unlink()
            except Exception:
                pass
        with self.lock:
            self.jobs.clear()

    def limpar_antigos(self):
        agora = time.time()
        with self.lock:
            velhos = [t for t, j in self.jobs.items()
                      if j["estado"] != "baixando" and agora - j["criado"] > TTL_SEGUNDOS]
        for t in velhos:
            self._remover(t)

    def _remover(self, token):
        with self.lock:
            j = self.jobs.pop(token, None)
        if j and j.get("arquivo"):
            try:
                Path(j["arquivo"]).unlink(missing_ok=True)
            except Exception:
                pass

    # ---------- API usada pelo bot.py ----------
    def iniciar(self, uid, vid, titulo="", artista="", origem="manual",
                consulta="", provedor_reserva=""):
        """Enfileira o download de um vídeo do YouTube.

        `consulta` é o nome da faixa usado quando o vídeo falha, e
        `provedor_reserva` é o provedor acionado se a busca também não der certo.
        """
        if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", str(vid or "")):
            raise ValueError("id de música inválido")
        origem = "automatico" if str(origem).lower() in ("automatico", "automático", "auto") else "manual"
        self.limpar_antigos()
        # A verificação e a criação são atômicas: manual e automático não abrem
        # duas transferências para a mesma faixa/conta em chamadas simultâneas.
        with self.lock:
            for existente in self.jobs.values():
                if existente["uid"] == uid and existente["vid"] == vid and existente["estado"] in ("na_fila", "baixando", "pronto"):
                    return existente["token"], True
            token = secrets.token_urlsafe(24)
            job = {"token": token, "uid": uid, "vid": vid, "origem": origem,
                   "estado": "na_fila", "progresso": 0, "msg": "Aguardando na fila…",
                   "arquivo": None, "nome": nome_seguro(f"{artista} - {titulo}" if artista else titulo, vid),
                   "criado": time.time(), "cancelar": False,
                   "consulta": str(consulta or "").strip()[:300],
                   "provedor_reserva": str(provedor_reserva or "").strip().lower()}
            self.jobs[token] = job
        threading.Thread(target=self._rodar, args=(token,), daemon=True).start()
        return token, False

    def iniciar_provedor(self, uid, provedor, source_id, titulo="", artista="",
                         album="", duracao=0, licenca_url="", fonte_url="",
                         atribuicao="", licenca_nome="", origem=""):
        """Insere um provedor de áudio na MESMA fila/controle de jobs do app.

        `origem` identifica quem pediu a transferência: "manual" (clique do usuário),
        "automatico" (preferência de download automático) ou vazio, que mantém o
        rótulo histórico "provedor_autorizado".
        """
        provedor = str(provedor or "").strip().lower()
        source_id = str(source_id or "").strip()
        servico = self.providers.get(provedor)
        if servico is None:
            raise ValueError("Provedor de áudio não disponível.")
        padrao = getattr(servico, "source_id_pattern", PADRAO_ID_NUMERICO)
        if len(source_id) > 500 or not padrao.fullmatch(source_id):
            raise ValueError("ID da faixa no provedor inválido.")
        origem = str(origem or "").strip().lower()
        origem = ("automatico" if origem in ("automatico", "automático", "auto")
                  else "manual" if origem == "manual" else "provedor_autorizado")
        try:
            duracao = max(0, int(duracao or 0))
        except (TypeError, ValueError):
            duracao = 0
        chave = f"{provedor}:{source_id}"
        self.limpar_antigos()
        with self.lock:
            for existente in self.jobs.values():
                if (existente.get("uid") == uid and existente.get("chave_provedor") == chave
                        and existente.get("estado") in ("na_fila", "baixando", "pronto")):
                    return existente["token"], True
            token = secrets.token_urlsafe(24)
            nome = nome_seguro(f"{artista} - {titulo}" if artista else titulo, source_id)
            self.jobs[token] = {
                "token": token, "uid": uid, "vid": f"{provedor}_{source_id}",
                "provedor": provedor, "source_id": source_id, "chave_provedor": chave,
                "origem": origem, "estado": "na_fila", "progresso": 0,
                "msg": "Aguardando na fila…", "arquivo": None, "nome": nome,
                "criado": time.time(), "cancelar": False, "duracao": duracao,
                "album": str(album or "")[:200], "licenca_url": str(licenca_url or "")[:500],
                "fonte_url": str(fonte_url or "")[:1000],
                "atribuicao": str(atribuicao or "")[:500],
                "licenca_nome": str(licenca_nome or "")[:100],
            }
        threading.Thread(target=self._rodar_provedor, args=(token,), daemon=True).start()
        return token, False

    def status(self, uid, token):
        with self.lock:
            j = self.jobs.get(token)
            if not j or j["uid"] != uid:
                return None
            nome_arq = j["nome"] + (Path(j["arquivo"]).suffix if j["arquivo"] else "")
            return {"estado": j["estado"], "progresso": j["progresso"], "msg": j["msg"],
                    "origem": j.get("origem", "manual"), "vid": j.get("vid"),
                    "provedor": j.get("provedor", ""),
                    "licenca_url": j.get("licenca_url", ""),
                    "fonte_url": j.get("fonte_url", ""),
                    "atribuicao": j.get("atribuicao", ""),
                    "licenca_nome": j.get("licenca_nome", ""),
                    "nome": j["nome"], "nome_arquivo": nome_arq,
                    "bytes": j.get("bytes", 0), "velocidade": j.get("velocidade", 0),
                    "eta": j.get("eta")}

    def arquivo(self, token):
        """Usado pela rota que o Android lê. Só entrega downloads PRONTOS."""
        with self.lock:
            j = self.jobs.get(token)
            if not j or j["estado"] != "pronto" or not j["arquivo"]:
                return None
            p = Path(j["arquivo"])
            if not p.exists():
                return None
            return p, j["nome"] + p.suffix

    def descartar(self, uid, token):
        """Cancela se estiver baixando; apaga o arquivo temporário se já estiver pronto."""
        with self.lock:
            j = self.jobs.get(token)
            if not j or j["uid"] != uid:
                return False
            j["cancelar"] = True
            baixando = j["estado"] == "baixando"
        if not baixando:
            self._remover(token)
        return True

    def origem_entrega(self, token):
        """uid e vid do job que está sendo entregue (marca de quem pediu o arquivo)."""
        with self.lock:
            j = self.jobs.get(token)
            if not j or j["estado"] != "pronto":
                return None
            return {"uid": j.get("uid", ""), "vid": str(j.get("vid") or "")}

    def entregue(self, token):
        """O Android terminou de copiar o arquivo: apaga a cópia temporária."""
        self._remover(token)

    # ---------- execução ----------
    def _set(self, token, **kw):
        with self.lock:
            j = self.jobs.get(token)
            if j:
                j.update(kw)

    def _rodar(self, token):
        with self.sem:
            with self.lock:
                j = self.jobs.get(token)
                if not j:
                    return
                vid = j["vid"]
                consulta_fallback = j.get("consulta") or ""
                provedor_fallback = j.get("provedor_reserva") or ""
            if self._cancelado(token):
                self._set(token, estado="cancelado", msg="Cancelado antes de iniciar")
                self._limpar_parciais(token)
                return
            self._set(token, estado="baixando", msg="Preparando transferência…")

            def hook(d):
                if self._cancelado(token):
                    raise Cancelado()
                estado = d.get("status")
                if estado == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    feito = d.get("downloaded_bytes") or 0
                    pct = int(min(98, feito * 100 / total)) if total else 0
                    self._set(token, progresso=pct, bytes=feito,
                              velocidade=d.get("speed") or 0, eta=d.get("eta"),
                              msg=f"Baixando… {pct}%" if total else "Baixando…")
                elif estado == "finished":
                    self._set(token, progresso=99, msg="Verificando arquivo…")

            # Várias estratégias de extração: alguns vídeos só expõem formatos para
            # determinados clientes do YouTube. Não contorna vídeos privados, pagos,
            # bloqueios de idade nem exigências de autenticação.
            estrategias = [
                ("formato de áudio preferencial", "bestaudio[ext=m4a]/bestaudio/best", None),
                ("cliente Android", "bestaudio/best", {"youtube": {"player_client": ["android"]}}),
                ("cliente Web", "bestaudio/best", {"youtube": {"player_client": ["web"]}}),
                ("cliente iOS", "bestaudio/best", {"youtube": {"player_client": ["ios"]}}),
            ]
            ultimo_erro = None
            total_tentativas = len(estrategias)
            for tentativa, (rotulo, formato, extractor_args) in enumerate(estrategias, start=1):
                if self._cancelado(token):
                    self._set(token, estado="cancelado", msg="Cancelado")
                    self._limpar_parciais(token)
                    self._remover(token)
                    return
                try:
                    self._limpar_parciais(token)
                    opts = {**self.opts_base(),
                            "format": formato,
                            "outtmpl": str(self.pasta / f"{token}.%(ext)s"),
                            "progress_hooks": [hook], "noprogress": True,
                            "continuedl": True, "overwrites": True,
                            "retries": 10, "fragment_retries": 10,
                            "extractor_retries": 5, "file_access_retries": 5,
                            "socket_timeout": 45, "concurrent_fragment_downloads": 1,
                            "quiet": True, "no_warnings": True,
                            "ignoreerrors": False}
                    if extractor_args:
                        opts["extractor_args"] = extractor_args
                    self._set(token, progresso=0,
                              msg=f"Tentativa {tentativa}/{total_tentativas}: {rotulo}…")
                    with self.ydl_cls(opts) as y:
                        info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=True)
                        if not info:
                            raise RuntimeError("o YouTube não retornou informações da música")
                        reqs = info.get("requested_downloads") or []
                        candidatos = [Path(x.get("filepath")) for x in reqs if x.get("filepath")]
                        try:
                            candidatos.append(Path(y.prepare_filename(info)))
                        except Exception:
                            pass
                    candidatos.extend(self.pasta.glob(f"{token}.*"))
                    arq = self._melhor_arquivo(candidatos)
                    if not arq:
                        raise RuntimeError("nenhum arquivo de áudio válido foi gerado")
                    self._set(token, estado="pronto", progresso=100,
                              msg="Download concluído; pronto para salvar",
                              arquivo=str(arq), bytes=arq.stat().st_size,
                              velocidade=0, eta=0)
                    return
                except Cancelado:
                    self._set(token, estado="cancelado", msg="Cancelado")
                    self._limpar_parciais(token)
                    self._remover(token)
                    return
                except Exception as e:
                    ultimo_erro = e
                    self._limpar_parciais(token)
                    if tentativa < total_tentativas and not self._cancelado(token):
                        self._set(token, progresso=0,
                                  msg=f"{rotulo} falhou; tentando outra forma ({tentativa}/{total_tentativas})…")
                        time.sleep(min(tentativa, 3))
                    else:
                        break
            if self._cancelado(token):
                self._set(token, estado="cancelado", msg="Cancelado")
                self._limpar_parciais(token)
                self._remover(token)
                return
            # O vídeo não desceu (removido, bloqueado, região): tenta pelo nome da faixa.
            if consulta_fallback:
                self._set(token, progresso=0,
                          msg="Vídeo indisponível; buscando a música pelo nome…")
                try:
                    if self._tentar_busca(token, consulta_fallback, hook):
                        return
                except Cancelado:
                    self._set(token, estado="cancelado", msg="Cancelado")
                    self._limpar_parciais(token)
                    self._remover(token)
                    return
            # Última tentativa: provedor de reserva (SpotDL), quando configurado.
            if provedor_fallback in self.providers and not self._cancelado(token):
                self._set(token, progresso=0,
                          msg=f"A busca não resolveu; tentando o provedor {provedor_fallback}…")
                with self.lock:
                    atual = self.jobs.get(token)
                    if atual:
                        atual["provedor"] = provedor_fallback
                        atual["source_id"] = consulta_fallback or vid
                self._baixar_provedor(token)
                return
            detalhe = str(ultimo_erro or "erro desconhecido").replace("\n", " ")
            detalhe = re.sub(r"\s+", " ", detalhe).strip()
            if any(x in detalhe.lower() for x in ("sign in", "confirm you're not a bot", "login required", "cookies")):
                dica = " O YouTube exige autenticação; configure cookies válidos no app."
            elif any(x in detalhe.lower() for x in ("private video", "video unavailable", "not available", "members-only")):
                dica = " Este vídeo não está disponível para download nesta conta/região."
            else:
                dica = ""
            self._set(token, estado="erro",
                      msg=("Não foi possível baixar após várias estratégias: " + detalhe + dica)[:300])
            self._limpar_parciais(token)

    def _melhor_arquivo(self, candidatos):
        extensoes_audio = {".m4a", ".mp3", ".webm", ".opus", ".ogg", ".aac", ".wav", ".flac", ".mp4"}
        validos, vistos = [], set()
        for p in candidatos:
            try:
                caminho = Path(p).resolve()
                if caminho in vistos or caminho.parent != self.pasta.resolve():
                    continue
                vistos.add(caminho)
                if (caminho.is_file() and caminho.suffix.lower() in extensoes_audio
                        and caminho.stat().st_size > 1024
                        and not caminho.name.endswith((".part", ".ytdl"))):
                    validos.append(caminho)
            except (OSError, RuntimeError):
                continue
        return max(validos, key=lambda p: p.stat().st_mtime) if validos else None

    def _tentar_busca(self, token, consulta, hook):
        """Baixa o primeiro resultado de "ytsearch" com o nome da faixa."""
        opts = {**self.opts_base(),
                "format": "bestaudio[ext=m4a]/bestaudio/best",
                "outtmpl": str(self.pasta / f"{token}.%(ext)s"),
                "progress_hooks": [hook], "noprogress": True,
                "continuedl": True, "overwrites": True,
                "retries": 10, "fragment_retries": 10, "extractor_retries": 5,
                "socket_timeout": 45, "quiet": True, "no_warnings": True,
                "noplaylist": True, "ignoreerrors": False}
        try:
            with self.ydl_cls(opts) as y:
                y.extract_info(f"ytsearch1:{consulta}", download=True)
        except Cancelado:
            raise
        except Exception as exc:
            detalhe = re.sub(r"\s+", " ", str(exc)).strip()
            self._set(token, progresso=0,
                      msg=("A busca pelo nome não funcionou: " + detalhe)[:300])
            return False
        arq = self._melhor_arquivo(self.pasta.glob(f"{token}.*"))
        if not arq:
            self._set(token, progresso=0, msg="A busca pelo nome não gerou arquivo de áudio.")
            return False
        self._set(token, estado="pronto", progresso=100,
                  msg="Vídeo original falhou; áudio obtido pela busca por nome",
                  arquivo=str(arq), bytes=arq.stat().st_size, velocidade=0, eta=0,
                  via_busca=True)
        return True

    def _rodar_provedor(self, token):
        with self.sem:
            self._baixar_provedor(token)

    def _baixar_provedor(self, token):
            with self.lock:
                job = self.jobs.get(token)
                if not job:
                    return
                provedor = self.providers.get(job.get("provedor"))
                source_id = job.get("source_id")
            if not provedor or self._cancelado(token):
                self._set(token, estado="cancelado", msg="Cancelado antes de iniciar")
                return
            self._set(token, estado="baixando",
                      msg=f"Conectando ao provedor {job.get('provedor', '')}…")

            def progresso(feito, total):
                if self._cancelado(token):
                    raise Cancelado()
                pct = min(98, int(feito * 100 / total)) if total else 0
                self._set(token, progresso=pct, bytes=feito, velocidade=0, eta=None,
                          msg=f"Baixando de {job.get('provedor', 'provedor')}… {pct}%" if total else "Baixando…")

            temporario = self.pasta / f"{token}.download"
            try:
                track, tamanho = provedor.download(
                    source_id, temporario, progress=progresso,
                    cancelled=lambda: self._cancelado(token))
                if self._cancelado(token):
                    raise Cancelado()
                extensao = str(track.get("extensao") or "").lower()
                if not re.fullmatch(r"[a-z0-9]{2,5}", extensao):
                    raise RuntimeError("extensão de áudio não reconhecida pelo provedor")
                destino = self.pasta / f"{token}.{extensao}"
                temporario.replace(destino)
                self._set(token, estado="pronto", progresso=100,
                          msg="Download autorizado concluído; pronto para salvar",
                          arquivo=str(destino), bytes=tamanho, velocidade=0, eta=0,
                          licenca_url=track.get("licenca_url", job.get("licenca_url", "")),
                          fonte_url=track.get("fonte_url", job.get("fonte_url", "")),
                          atribuicao=track.get("atribuicao", job.get("atribuicao", "")),
                          licenca_nome=track.get("licenca_nome", job.get("licenca_nome", "")))
            except (Cancelado, InterruptedError):
                self._limpar_parciais(token)
                self._set(token, estado="cancelado", msg="Download cancelado")
            except Exception as exc:
                self._limpar_parciais(token)
                detalhe = re.sub(r"\s+", " ", str(exc)).strip()
                self._set(token, estado="erro",
                          msg=(f"Falha no provedor {job.get('provedor', '')}: " + detalhe)[:300])

    def _cancelado(self, token):
        with self.lock:
            j = self.jobs.get(token)
            return not j or bool(j.get("cancelar"))

    def _limpar_parciais(self, token):
        for p in self.pasta.glob(f"{token}.*"):
            try:
                p.unlink()
            except Exception:
                pass
