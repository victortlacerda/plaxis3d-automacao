# -*- coding: utf-8 -*-
"""App local das sapatas: o app de locação com o painel e os resultados das sapatas (tela_sapatas.js), ligado ao PLAXIS.

Usa o servidor de estacas3d (só atende este computador, chave por abertura, senha só na memória) e troca o que é
próprio das sapatas: a conferência do caso, a rodada e a pasta de resultados."""
from __future__ import annotations

import contextlib
import json
import os
import secrets
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser

from estacas3d import api
from estacas3d import servidor as S

from . import RAIZ
from . import entrada as E

PORTA = 8790
APP = "sapatas-plaxis3d"
TELA = RAIZ / "sapatas3d" / "tela_sapatas.js"


def preparar(contrato):
    caso, av = E.de_locacao(contrato)
    der = E.derivados(caso)
    return caso, der, av + der["avisos"]


def executar(s_i, g_i, caso, der, avisos, pasta, senha, calcular, eco=print):
    """Monta, calcula, lê o Output e grava resultado.json. Usado pelo app e pela linha de comando."""
    from .extrair import ExtratorSapatas
    from .modelo import rodar
    res = {"id": caso["id"], "tipo": "sapatas", "ok": False, "calculado": False, "avisos": list(avisos), "erro": None,
           "data": time.strftime("%d/%m/%Y %H:%M"),
           "sapatas": [{k: s[k] for k in ("nome", "x", "y", "cantos", "B")} for s in der["sapatas"]]}
    E.salvar(caso, str(pasta / "caso.json"))
    info = rodar(s_i, g_i, caso, der, str(pasta), senha=senha, calcular=calcular, eco=eco)
    res["avisos"] += info["avisos"]
    res.update({k: info.get(k) for k in ("projeto", "ok", "erro", "parou", "calculado")}, fases=info.get("fases_calc"))
    recusados = sum(x.startswith("[ignorado]") for x in info["log_api"])
    if recusados:
        res["avisos"].append(f"{recusados} comando(s) opcional(is) recusados pelo PLAXIS; detalhes em modelo_info.json.")
    if info["calculado"]:
        eco(">>> Lendo os resultados no Output")
        ex = ExtratorSapatas(g_i, senha, info, eco=eco)
        try:
            arqs = ex.extrair(str(pasta))
            res.update(ex.dados)
            res["avisos"] += ex.avisos
            res["arquivos"] = [os.path.basename(a) for a in arqs.values()]
        except Exception as e:  # noqa: BLE001
            res["avisos"].append(f"calculou, mas a leitura dos resultados falhou: {e}")
    gravar(pasta, res)
    return res


def gravar(pasta, res):
    with open(pasta / "resultado.json", "w", encoding="utf-8") as fh:
        json.dump(S.limpo(res), fh, ensure_ascii=False, default=str)


class Trabalho(S.Trabalho):
    def _rodar(self, caso, der, avisos, porta, senha, calcular):
        pasta, erro = S.RESULTADOS / caso["id"], None
        try:
            api.garantir_plxscripting(self.plaxis_python)
            try:
                s_i, g_i = api.conectar(porta, senha)
            except Exception as e:  # noqa: BLE001
                raise api.ErroPlaxis(f"não conectei ao PLAXIS 3D na porta {porta}. Confira se o Input está aberto com o "
                                     f"servidor de scripts ativo e se a senha é a do 3D ({type(e).__name__}).") from None
            self.senha = senha
            erro = executar(s_i, g_i, caso, der, avisos, pasta, senha, calcular, self.dizer)["erro"]
        except Exception as e:  # noqa: BLE001
            erro = str(e) or type(e).__name__
            if not isinstance(e, api.ErroPlaxis):
                self.dizer(traceback.format_exc()[-1500:])
        self.dizer("Terminou com erro: " + erro if erro else "Concluído.")
        with self.lock:
            self.erro, self.fim, self.rodando = erro, time.time(), False
            self.etapa = "Erro" if erro else "Concluído"


def criar_handler(trabalho, chave, porta):
    Base = S.criar_handler(trabalho, chave, porta)
    pagina, hosts = S.achar_pagina(), {f"127.0.0.1:{porta}", f"localhost:{porta}"}

    class H(Base):
        def do_GET(self):
            rota = urllib.parse.urlparse(self.path).path
            if self.headers.get("Host") in hosts:
                if rota in ("/", "/index.html"):
                    html = pagina.read_text(encoding="utf-8").replace("APP_ESTACAS.bat", "APP_SAPATAS.bat")
                    html = html.replace("lido pelo modelador de estacas", "lido pelos modeladores").replace("o número de estacas", "o número de sapatas")
                    html = html.replace("<head>", "<head>\n<script>window.__LOCAL__ = " + json.dumps(chave) + ";</script>", 1)
                    antes, fim = html.rsplit("</body>", 1)
                    html = f"{antes}<script>\n{TELA.read_text(encoding='utf-8')}\n</script>\n</body>{fim}"
                    return self._enviar(html.encode("utf-8"), "text/html; charset=utf-8")
                if rota == "/api/ping":
                    return self._json({"app": APP})
            return super().do_GET()

        def _comando(self, rota, d):
            if rota not in ("/api/conferir", "/api/rodar"):
                return super()._comando(rota, d)
            caso, der, av = preparar(d.get("contrato") or {})
            if rota == "/api/conferir":
                return self._json({"resumo": E.resumo(caso, der), "avisos": av})
            senha = d.get("senha") or trabalho.senha or os.environ.get("PLAXIS_PASSWORD") or S.arquivo_senha()
            if not senha:
                raise ValueError("digite a senha do servidor de scripts do PLAXIS 3D")
            ok = trabalho.iniciar(caso, der, av, S.porta_valida(d), str(senha), not d.get("so_montar"))
            return self._json({"id": trabalho.id} if ok else {"erro": "já há um cálculo em andamento"})
    return H


def criar(porta=PORTA, plaxis_python=None, raiz=RAIZ):
    """Cria o servidor na primeira porta livre, com os resultados em <raiz>/resultados."""
    S.RAIZ, S.RESULTADOS = raiz, raiz / "resultados"
    S.RESULTADOS.mkdir(parents=True, exist_ok=True)
    for p in range(porta, porta + 20):
        trabalho = Trabalho(plaxis_python)
        try:
            return S.ServidorExclusivo(("127.0.0.1", p), criar_handler(trabalho, secrets.token_urlsafe(24), p)), p, trabalho
        except OSError:
            continue
    raise SystemExit("Nenhuma porta livre para o app.")


def ja_aberto(porta):
    with contextlib.suppress(Exception):
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/ping", timeout=1) as r:
            return json.load(r).get("app") == APP
    return False


def servir(porta=PORTA, abrir=True, plaxis_python=None):
    if ja_aberto(porta):
        print("O app já está aberto em outra janela; abrindo o navegador nele.")
        if abrir:
            webbrowser.open(f"http://127.0.0.1:{porta}/")
        return
    srv, porta, _ = criar(porta, plaxis_python)
    url = f"http://127.0.0.1:{porta}/"
    print(f"App de sapatas em {url}\nDeixe esta janela aberta enquanto usar o app. Para sair, feche a janela.")
    if abrir:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    with contextlib.suppress(KeyboardInterrupt):
        srv.serve_forever()
