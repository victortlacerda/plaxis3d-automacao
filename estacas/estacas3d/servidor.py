# -*- coding: utf-8 -*-
"""Servidor local do app (só neste computador, 127.0.0.1), no padrão da cortina-atirantada. Só biblioteca padrão.

Entrega a página do app de locação e, por ela, confere o caso, monta e calcula no PLAXIS 3D numa thread e devolve
os resultados. Proteções: só atende o próprio endereço local (Host) e, nos comandos, exige a chave sorteada a cada
abertura, que vai embutida na página; outro site aberto no navegador não consegue mandar rodar nada.
A senha do PLAXIS fica só na memória deste processo: não vai para arquivo nem para o log.
"""
from __future__ import annotations

import contextlib
import glob
import json
import math
import mimetypes
import os
import re
import secrets
import subprocess
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import api
from . import entrada as E

RAIZ = Path(__file__).resolve().parents[1]
RESULTADOS = RAIZ / "resultados"
PORTA = 8770
PAGINAS = (RAIZ / "locacao-fundacoes" / "index.html", RAIZ.parent / "locacao-fundacoes" / "index.html")
MAX_CORPO = 20 * 1024 * 1024
ID_OK = re.compile(r"[A-Za-z0-9_\-]{1,80}")


def achar_pagina():
    for p in PAGINAS:
        if p.is_file():
            return p
    raise SystemExit("Não achei locacao-fundacoes/index.html ao lado do modelador.")


def achar_plaxis():
    """Executável do PLAXIS 3D Input nas pastas usuais, ou None."""
    base = os.environ.get("ProgramFiles", r"C:\Program Files")
    for marca in ("Seequent", "Bentley", "Plaxis"):
        for padrao in ("*3D*Input*.exe", os.path.join("*", "*3D*Input*.exe"), os.path.join("*", "*", "*3D*Input*.exe")):
            achados = sorted(glob.glob(os.path.join(base, marca, padrao)))
            if achados:
                return achados[-1]
    return None


def abrir_independente(cmd):
    """Abre o PLAXIS fora da árvore deste processo: fechar o app não fecha o PLAXIS."""
    if os.name != "nt":
        return subprocess.Popen(cmd, start_new_session=True)
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        return subprocess.Popen(cmd, creationflags=base | subprocess.CREATE_BREAKAWAY_FROM_JOB, close_fds=True)
    except OSError:
        return subprocess.Popen(cmd, creationflags=base, close_fds=True)


def preparar(contrato):
    """Contrato -> (caso, derivados, avisos). Levanta ValueError com a mensagem para a tela."""
    caso, av = E.de_locacao(contrato)
    if caso.get("solo_de_exemplo"):
        raise ValueError("falta o solo: preencha as camadas na aba Solo")
    der = E.derivados(caso)
    return caso, der, av + der["avisos"]


def pasta_livre(ident):
    """resultados/<id>, ou <id>_2, _3... se já houver rodada, para não apagar resultado anterior."""
    ident, n = ident[:70], 2
    novo = ident
    while (RESULTADOS / novo).exists():
        novo, n = f"{ident}_{n}", n + 1
    return novo


def limpo(x):
    """Troca NaN e infinito por None: o navegador não lê esses valores em JSON."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: limpo(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [limpo(v) for v in x]
    return x


class Trabalho:
    def __init__(self, plaxis_python=None):
        self.lock = threading.Lock()
        self.rodando, self.log, self.etapa = False, [], ""
        self.erro, self.id, self.inicio, self.fim = None, None, None, None
        self.senha, self.plaxis_python = None, plaxis_python

    def dizer(self, *a):
        for lin in " ".join(str(x) for x in a).split("\n"):
            if not lin.strip():
                continue
            with self.lock:
                self.log.append(lin)
                if lin.startswith(">>> "):
                    self.etapa = lin[4:]

    def iniciar(self, caso, der, avisos, porta, senha, calcular):
        with self.lock:
            if self.rodando:
                return False
            self.rodando, self.log, self.etapa, self.erro = True, [], "Conectando ao PLAXIS 3D", None
            self.inicio, self.fim, self.id = time.time(), None, pasta_livre(caso["id"])
            caso["id"] = self.id
        threading.Thread(target=self._rodar, args=(caso, der, avisos, porta, senha, calcular), daemon=True).start()
        return True

    def _rodar(self, caso, der, avisos, porta, senha, calcular):
        res = {"id": caso["id"], "ok": False, "calculado": calcular, "avisos": list(avisos), "erro": None,
               "data": time.strftime("%d/%m/%Y %H:%M"),
               "grupos": {e["nome"]: e.get("grupo") or "" for e in caso["estacas"]},
               "blocos": [b["grupo"] for b in der["blocos"]]}
        pasta = RESULTADOS / caso["id"]
        try:
            api.garantir_plxscripting(self.plaxis_python)
            try:
                s_i, g_i = api.conectar(porta, senha)
            except Exception as e:  # noqa: BLE001
                if isinstance(e, api.ErroPlaxis):       # porta de outro programa: o motivo já vem pronto
                    raise
                raise api.ErroPlaxis(f"não conectei ao PLAXIS 3D na porta {porta}. Confira se o Input está aberto com o "
                                     f"servidor de scripts ativo e se a senha é a do 3D ({type(e).__name__}).") from None
            self.senha = senha
            from .modelo import rodar
            E.salvar(caso, str(pasta / "caso.json"))
            info = rodar(s_i, g_i, caso, der, str(pasta), senha=senha, calcular=calcular, eco=self.dizer)
            res["avisos"] += info.get("avisos") or []
            res["projeto"], res["ok"], res["erro"] = info["projeto"], info["ok"], info.get("erro")
            res["fases"] = info.get("fases_calc")
            alt = [x for x in info["log_api"] if x.startswith("[ignorado]")]
            if alt:
                res["avisos"].append(f"{len(alt)} comando(s) opcional(is) recusados pelo PLAXIS; detalhes em modelo_info.json.")
            # mesmo com ruptura na fase Carga há curva até o ponto em que parou
            if calcular and info.get("fases_calc"):
                self.dizer(">>> Lendo os resultados no Output")
                from .extrair import Extrator
                ex = Extrator(g_i, senha, info, eco=self.dizer)
                try:
                    arqs = ex.extrair(str(pasta))
                    res.update(ex.dados)
                    res["arquivos"] = [os.path.basename(a) for a in arqs.values()]
                    if not any(ex.dados["N"].values()):
                        res["avisos"].append("a força normal nas estacas não veio do Output; veja extracao_log.json.")
                    if not ex.dados["curva"]:
                        res["avisos"].append("a curva carga × recalque não veio do Output; veja extracao_log.json.")
                except Exception as e:  # noqa: BLE001
                    res["avisos"].append(f"calculou, mas a leitura dos resultados falhou: {e}")
        except Exception as e:  # noqa: BLE001
            res["ok"], res["erro"] = False, str(e) or type(e).__name__
            if not isinstance(e, api.ErroPlaxis):
                self.dizer(traceback.format_exc()[-1500:])
        if pasta.exists():
            with open(pasta / "resultado.json", "w", encoding="utf-8") as fh:
                json.dump(limpo(res), fh, ensure_ascii=False, default=str)
        self.dizer(("Concluído." if res["ok"] else "Terminou com erro: " + str(res["erro"])))
        with self.lock:
            self.erro, self.fim, self.rodando = res["erro"], time.time(), False
            self.etapa = "Concluído" if res["ok"] else "Erro"

    def estado(self, desde=0):
        with self.lock:
            return {"rodando": self.rodando, "etapa": self.etapa, "log": self.log[desde:], "n": len(self.log),
                    "erro": self.erro, "id": self.id,
                    "segundos": round((self.fim or time.time()) - self.inicio) if self.inicio else 0}


def criar_handler(trabalho, chave, porta):
    pagina = achar_pagina()
    hosts = {f"127.0.0.1:{porta}", f"localhost:{porta}"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _enviar(self, dados, tipo, codigo=200):
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(dados)

        def _json(self, d, codigo=200):
            self._enviar(json.dumps(d, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8", codigo)

        def _autorizado(self):
            return self.headers.get("Host") in hosts and secrets.compare_digest(self.headers.get("X-Chave") or "", chave)

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                return self._json({"erro": "endereço não aceito"}, 403)
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                html = pagina.read_text(encoding="utf-8").replace(
                    "<head>", "<head>\n<script>window.__LOCAL__ = " + json.dumps(chave) + ";</script>", 1)
                return self._enviar(html.encode("utf-8"), "text/html; charset=utf-8")
            if u.path == "/api/ping":
                return self._json({"app": "estacas-plaxis3d"})
            if u.path.startswith("/resultados/"):
                alvo = (RAIZ / urllib.parse.unquote(u.path[1:])).resolve()
                if RESULTADOS.resolve() not in alvo.parents or alvo.suffix not in (".csv", ".png", ".json") or not alvo.is_file():
                    return self._json({"erro": "arquivo não encontrado"}, 404)
                return self._enviar(alvo.read_bytes(), mimetypes.guess_type(alvo.name)[0] or "application/octet-stream")
            if not self._autorizado():
                return self._json({"erro": "recarregue a página"}, 403)
            if u.path == "/api/info":
                tem = bool(trabalho.senha or os.environ.get("PLAXIS_PASSWORD") or arquivo_senha())
                return self._json({"tem_senha": tem, "exe": achar_plaxis(), "casos": listar_casos()})
            if u.path == "/api/estado":
                try:
                    desde = max(0, int(q.get("desde", ["0"])[0]))
                except ValueError:
                    desde = 0
                return self._json(trabalho.estado(desde))
            if u.path == "/api/caso":
                ident = q.get("id", [""])[0]
                arq = RESULTADOS / ident / "resultado.json"
                if not ID_OK.fullmatch(ident) or not arq.is_file():
                    return self._json({"erro": "caso não encontrado"}, 404)
                return self._enviar(arq.read_bytes(), "application/json; charset=utf-8")
            return self._json({"erro": "não existe"}, 404)

        def do_POST(self):
            if not self._autorizado():
                return self._json({"erro": "recarregue a página"}, 403)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= MAX_CORPO:
                    return self._json({"erro": "arquivo grande demais"}, 413)
                d = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                if not isinstance(d, dict):
                    raise ValueError
            except ValueError:
                return self._json({"erro": "dados inválidos"}, 400)
            try:
                return self._comando(urllib.parse.urlparse(self.path).path, d)
            except (ValueError, KeyError, TypeError) as e:
                return self._json({"erro": str(e) or type(e).__name__})

        def _comando(self, rota, d):
            if rota in ("/api/conferir", "/api/rodar"):
                caso, der, av = preparar(d.get("contrato") or {})
                if rota == "/api/conferir":
                    return self._json({"resumo": E.resumo(caso, der), "avisos": av})
                senha = d.get("senha") or trabalho.senha or os.environ.get("PLAXIS_PASSWORD") or arquivo_senha()
                if not senha:
                    raise ValueError("digite a senha do servidor de scripts do PLAXIS 3D")
                ok = trabalho.iniciar(caso, der, av, porta_valida(d), str(senha), not d.get("so_montar"))
                return self._json({"id": trabalho.id} if ok else {"erro": "já há um cálculo em andamento"})
            if rota == "/api/abrir_plaxis":
                exe = d.get("exe") or achar_plaxis()
                if not exe or not Path(exe).is_file() or not re.search(r"input[^\\/]*\.exe$", exe, re.I):
                    raise ValueError("não achei o PLAXIS 3D Input; informe o caminho do executável")
                senha = d.get("senha") or trabalho.senha
                if not senha:
                    raise ValueError("digite a senha que o servidor de scripts vai usar")
                donos = api.donos_da_porta(porta_valida(d))
                if donos:
                    raise ValueError(f"a porta {porta_valida(d)} já está em uso por "
                                     + ", ".join(os.path.basename(x.replace("\\", "/")) for x in donos)
                                     + "; informe outra porta livre, por exemplo 10010")
                abrir_independente([exe, f"--AppServerPort={porta_valida(d)}", f"--AppServerPassword={senha}"])
                trabalho.senha = str(senha)
                return self._json({"ok": True})
            if rota == "/api/abrir_pasta":
                ident = d.get("id") or ""
                alvo = RESULTADOS / ident
                if not ID_OK.fullmatch(ident) or not alvo.is_dir():
                    raise ValueError("pasta não encontrada")
                if hasattr(os, "startfile"):
                    os.startfile(str(alvo))  # noqa: S606
                return self._json({"pasta": str(alvo)})
            return self._json({"erro": "não existe"}, 404)
    return H


def porta_valida(d):
    p = int(d.get("porta") or 10000)
    if not 1 <= p <= 65535:
        raise ValueError("porta inválida")
    return p


def arquivo_senha():
    for p in (RAIZ / "windows" / "senha_plaxis3d.txt", RAIZ / "senha_plaxis3d.txt"):
        if p.is_file():
            return p.read_text(encoding="utf-8").strip() or None
    return None


def listar_casos():
    arqs = sorted(RESULTADOS.glob("*/resultado.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [p.parent.name for p in arqs[:50] if ID_OK.fullmatch(p.parent.name)]


class ServidorExclusivo(ThreadingHTTPServer):
    """No Windows, SO_REUSEADDR deixaria dois programas na mesma porta; aqui ela é exclusiva."""
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def ja_aberto(porta):
    with contextlib.suppress(Exception):
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/ping", timeout=1) as r:
            return json.load(r).get("app") == "estacas-plaxis3d"
    return False


def criar(porta=PORTA, plaxis_python=None):
    """Cria o servidor na primeira porta livre. Devolve (servidor, porta, trabalho)."""
    for p in range(porta, porta + 20):
        trabalho = Trabalho(plaxis_python)
        try:
            return ServidorExclusivo(("127.0.0.1", p), criar_handler(trabalho, secrets.token_urlsafe(24), p)), p, trabalho
        except OSError:
            continue
    raise SystemExit("Nenhuma porta livre para o app.")


def servir(porta=PORTA, abrir=True, plaxis_python=None):
    if ja_aberto(porta):
        print("O app já está aberto em outra janela; abrindo o navegador nele.")
        if abrir:
            webbrowser.open(f"http://127.0.0.1:{porta}/")
        return
    srv, porta, _ = criar(porta, plaxis_python)
    url = f"http://127.0.0.1:{porta}/"
    print(f"App de estacas em {url}\nDeixe esta janela aberta enquanto usar o app. Para sair, feche a janela.")
    if abrir:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    with contextlib.suppress(KeyboardInterrupt):
        srv.serve_forever()
