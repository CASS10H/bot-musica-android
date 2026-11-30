"""Inicia o VYBE no PC (Windows, Linux ou macOS).

Usa o mesmo backend Python e o mesmo painel do aplicativo Android, sem
Chaquopy e sem a camada Kotlin. O painel abre no navegador padrao e o audio
toca nele, como no celular.

Uso:
    python vybe_pc.py
    python vybe_pc.py --sem-navegador
    python vybe_pc.py --porta 8100
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path


def _raiz() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


RAIZ = _raiz()
CONGELADO = bool(getattr(sys, "frozen", False))
BACKEND = (RAIZ / "backend") if CONGELADO else (RAIZ / "app" / "src" / "main" / "python")
ASSETS = (RAIZ / "assets" / "bot-musica") if CONGELADO else (RAIZ / "app" / "src" / "main" / "assets" / "bot-musica")


def _ip_local() -> str:
    """IP da máquina na rede local (o destino do UDP não recebe nada)."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "IP-do-PC"


def pasta_dados() -> Path:
    escolhida = os.getenv("VYBE_DATA_DIR")
    if escolhida:
        return Path(escolhida).expanduser()
    if os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    return base / "VYBE"


def preparar_painel(dados: Path) -> None:
    dados.mkdir(parents=True, exist_ok=True)
    if not ASSETS.is_dir():
        raise SystemExit(f"Pasta do painel nao encontrada: {ASSETS}")
    for origem in ASSETS.glob("*"):
        destino = dados / origem.name
        if origem.is_dir():
            shutil.copytree(origem, destino, dirs_exist_ok=True)
            continue
        if not origem.is_file():
            continue
        if not destino.exists() or origem.stat().st_mtime > destino.stat().st_mtime:
            shutil.copy2(origem, destino)


CONTA_PC_INICIO = "<!-- vybe-conta-pc -->"
CONTA_PC_FIM = "<!-- /vybe-conta-pc -->"
CONTA_PC_SCRIPT = CONTA_PC_INICIO + """
<script>
/* Ponte equivalente ao TikMusicAuth do APK: o painel chama estes metodos de forma
   sincrona, entao falamos com o backend local por XHR sincrono. Fora de 127.0.0.1
   (celular na mesma rede) a ponte nao existe e vale o login local com convite. */
(function () {
  var h = location.hostname;
  if (window.TikMusicAuth) return;
  if (!(h === '127.0.0.1' || h === 'localhost' || h === '::1' || h === '[::1]')) return;
  var token = null;
  function chamar(caminho, corpo) {
    var x = new XMLHttpRequest();
    x.open(corpo === undefined ? 'GET' : 'POST', caminho, false);
    if (corpo !== undefined) x.setRequestHeader('Content-Type', 'application/json');
    try { x.send(corpo === undefined ? null : JSON.stringify(corpo)); }
    catch (e) { return '{"ok":false,"erro":"O VYBE local nao respondeu."}'; }
    if (!x.responseText) return '{"ok":false,"erro":"Resposta vazia do VYBE local (' + x.status + ')."}';
    return x.responseText;
  }
  function ler(caminho, corpo) {
    try { return JSON.parse(chamar(caminho, corpo)); }
    catch (e) { return { ok: false, erro: 'Resposta invalida do VYBE local.' }; }
  }
  function guardar(r) { token = (r && r.token) || ''; return r; }
  window.TikMusicAuth = {
    registrar: function (nome, email, senha, convite) {
      return JSON.stringify(guardar(ler('/api/conta/registrar', {nome: nome, email: email, senha: senha, convite: convite})));
    },
    entrar: function (email, senha) {
      return JSON.stringify(guardar(ler('/api/conta/entrar', {email: email, senha: senha})));
    },
    sair: function () { token = ''; return JSON.stringify(ler('/api/conta/sair', {})); },
    recuperarSenha: function (email) {
      return JSON.stringify(ler('/api/conta/recuperar', {email: email}));
    },
    redefinirSenha: function (link, senha) {
      return JSON.stringify(ler('/api/conta/redefinir', {link: link, senha: senha}));
    },
    obterAccessToken: function () {
      if (token === null) token = String(ler('/api/conta/token').token || '');
      return token;
    },
    souAdmin: function () { return !!ler('/api/conta/sessao').admin; },
    listarConvites: function () { return JSON.stringify(ler('/api/conta/convites')); },
    gerarConvites: function (quantidade, dias) {
      return JSON.stringify(ler('/api/conta/convites', {quantidade: quantidade, dias: dias}));
    },
    apagarConvite: function (codigo) {
      return JSON.stringify(ler('/api/conta/convites/' + encodeURIComponent(codigo) + '/apagar', {}));
    },
    apagarConvitesUsados: function () { return JSON.stringify(ler('/api/conta/convites/usados/apagar', {})); }
  };
})();
</script>
""" + CONTA_PC_FIM


def _versao_local() -> dict:
    """Mesma versão do APK: version.json na raiz do projeto (ou ao lado do executável)."""
    candidatos = [Path(__file__).resolve().parent.parent / "version.json"]
    if getattr(sys, "_MEIPASS", ""):
        candidatos.append(Path(sys._MEIPASS) / "version.json")
    for caminho in candidatos:
        try:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(dados, dict) and dados.get("versao"):
            return {"versao": str(dados["versao"]), "code": int(dados.get("code") or 0)}
    return {"versao": os.getenv("VYBE_APP_VERSION", "desconhecida"),
            "code": int(os.getenv("VYBE_APP_CODE", "0") or 0)}


def injetar_conta_pc(painel: Path) -> None:
    """Coloca a ponte da conta VYBE na copia do painel usada pelo servidor local."""
    if not painel.is_file():
        return
    html = painel.read_text(encoding="utf-8")
    if CONTA_PC_INICIO in html and CONTA_PC_FIM in html:
        inicio = html.index(CONTA_PC_INICIO)
        fim = html.index(CONTA_PC_FIM, inicio) + len(CONTA_PC_FIM)
        html = html[:inicio] + html[fim:].lstrip("\n")
    if "</body>" not in html:
        return
    painel.write_text(html.replace("</body>", CONTA_PC_SCRIPT + "\n</body>", 1), encoding="utf-8")


def abrir_quando_pronto(url: str, limite: float = 40.0) -> None:
    fim = time.time() + limite
    while time.time() < fim:
        try:
            with urllib.request.urlopen(url, timeout=2) as resposta:
                if resposta.status < 500:
                    webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.6)


def main() -> None:
    parser = argparse.ArgumentParser(description="VYBE para PC")
    parser.add_argument("--porta", type=int, default=int(os.getenv("VYBE_PORT", "8000")))
    parser.add_argument("--sem-navegador", action="store_true")
    parser.add_argument("--rede", action="store_true",
                        help="aceita conexoes da rede local (iPhone, tablet, outro PC)")
    args = parser.parse_args()

    dados = pasta_dados()
    preparar_painel(dados)
    injetar_conta_pc(dados / "painel.html")

    os.environ["BOT_DATA_DIR"] = str(dados)
    os.environ["HOST"] = "0.0.0.0" if args.rede else "127.0.0.1"
    os.environ["PORT"] = str(args.porta)
    os.environ.setdefault("BOT_STREAMING", "1")
    os.environ.setdefault("BOT_CONVITE", "HENRI")
    os.environ.setdefault("BOT_MAX_USUARIOS", "20")
    os.environ.setdefault("BOT_MAX_GB", "10")
    # Cadastro local (celular na mesma rede) continua exigindo o codigo BOT_CONVITE;
    # no proprio PC quem manda e a conta VYBE (e-mail + codigo de convite).
    # A mesma versão do APK: o card de atualizações compara com o canal publicado.
    versao = _versao_local()
    os.environ.setdefault("VYBE_APP_VERSION", versao["versao"])
    os.environ.setdefault("VYBE_APP_CODE", str(versao["code"]))

    sys.path.insert(0, str(BACKEND))
    url = f"http://127.0.0.1:{args.porta}/"
    if not args.sem_navegador:
        threading.Thread(target=abrir_quando_pronto, args=(url,), daemon=True).start()

    print(f"VYBE para PC - dados em {dados}")
    print(f"Painel: {url}  (feche esta janela para encerrar)")
    if args.rede:
        print(f"iPhone/tablet na mesma rede Wi-Fi: http://{_ip_local()}:{args.porta}/")

    import bot

    try:
        asyncio.run(bot.main())
    except KeyboardInterrupt:
        print("\nEncerrado.")


if __name__ == "__main__":
    main()
