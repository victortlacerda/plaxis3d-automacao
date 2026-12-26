# -*- coding: utf-8 -*-
"""App local de ponta a ponta com o plxscripting FALSO: modelos constitutivos, servidor e tela (se houver Playwright).
Números do Output inventados; testa o fluxo e os comandos enviados, não o PLAXIS."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "testes" / "fakes"), str(RAIZ)]
import plxscripting.easy as F  # noqa: E402
from estacas3d import api, contrato_locacao as CL, entrada as E, modelo as M, servidor as S  # noqa: E402

api.donos_da_porta = lambda p: ["C:\\Plaxis3DInput.exe" if p == 10000 else "C:\\Plaxis3DOutput.exe"]      # PLAXIS falso

falhas = []


def checar(cond, msg):
    print(("ok    " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


BASE = {"espessura": 5.0, "gamma_unsat": 17.0, "gamma_sat": 19.0, "qs": 40.0, "qb": 2000.0}
VAL = {
    "MC": dict(E=2e4, nu=.3, c=5.0, phi=30.0, psi=0.0), "LE": dict(E=2e4, nu=.3),
    "HS": dict(E50=4e4, Eoed=4e4, Eur=12e4, m=.5, nu_ur=.2, pref=100.0, c=1.0, phi=35.0, psi=5.0, OCR=1.0),
    "HSsmall": dict(E50=4e4, Eoed=4e4, Eur=12e4, m=.5, nu_ur=.2, pref=100.0, c=1.0, phi=35.0, psi=5.0, G0=12e4, gamma07=2e-4, OCR=2.0),
    "SS": dict(lambda_mod=.1, kappa_mod=.02, nu_ur=.15, c=1.0, phi=25.0, psi=0.0, OCR=1.5),
    "MCC": {"lambda": .1, "kappa": .02, "M": 1.2, "nu_ur": .2, "e_init": 1.0, "phi_inter": 25.0, "OCR": 1.0},
}
camadas = [dict(BASE, nome="Camada", modelo=m, drenagem="UA" if m == "SS" else "D", **v) for m, v in VAL.items()]
checar(set(VAL) == set(CL.MODELOS_SOLO), "todos os modelos no teste")
checar(all(k in M.ATRIBUTOS for m in CL.MODELOS_SOLO.values() for k in m["campos"]), "todo parâmetro tem atributo do PLAXIS")
for c in camadas:
    checar(not CL.problemas_camada(c), f"{c['modelo']}: valores aceitos")
for m, k, v in (("HS", "Eur", 3e4), ("HSsmall", "G0", 1e4), ("SS", "kappa_mod", .2), ("MCC", "lambda", .01), ("HS", "OCR", .5), ("HS", "m", 2)):
    checar(CL.problemas_camada(dict(BASE, nome="x", modelo=m, **dict(VAL[m], **{k: v}))), f"{m} com {k} = {v}: recusado")

L = json.load(open(RAIZ / "exemplos" / "locacao_exemplo_plaxis3d.json", encoding="utf-8"))
L["solo"] = {"nivel_agua": -2.0, "camadas": camadas}
L["dominio_sugerido"]["profundidade"] = 40

tmp = tempfile.TemporaryDirectory()
S.RESULTADOS = Path(tmp.name) / "resultados"
S.RESULTADOS.mkdir()
S.RAIZ = Path(tmp.name)
os.environ.pop("PLAXIS_PASSWORD", None)
srv, porta, trab = S.criar(18770)
threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{porta}"


def req(rota, corpo=None, chave=None, host=None):
    r = urllib.request.Request(U + rota, data=json.dumps(corpo).encode() if corpo is not None else None)
    if chave:
        r.add_header("X-Chave", chave)
    if host:
        r.add_header("Host", host)
    try:
        with urllib.request.urlopen(r, timeout=10) as x:
            t = x.read().decode("utf-8")
            return x.status, (json.loads(t) if "json" in x.headers["Content-Type"] else t)
    except urllib.error.HTTPError as e:
        return e.code, None


chave = req("/")[1].split('__LOCAL__ = "')[1].split('"')[0]
checar(req("/api/rodar", {"contrato": L, "senha": "x"})[0] == 403 and not F.LOG, "sem a chave da página: não roda")
checar(req("/", host="site-malicioso.com")[0] == 403, "endereço de outro site: não entrega a página")
checar(req("/resultados/..%2F..%2Fetc%2Fpasswd")[0] == 404 and req("/api/caso?id=..%2F..", chave=chave)[0] == 404, "não lê fora da pasta de resultados")
sem = dict(L)
sem.pop("solo")
checar("falta o solo" in req("/api/rodar", {"contrato": sem, "senha": "x"}, chave)[1]["erro"], "sem solo: recusa")
checar("senha" in req("/api/rodar", {"contrato": L}, chave)[1]["erro"], "sem senha: pede a senha")
checar("Soft Soil, Undrained A" in req("/api/conferir", {"contrato": L}, chave)[1]["resumo"], "conferência lista os modelos")


def espera():
    for _ in range(300):
        e = req("/api/estado", chave=chave)[1]
        if not e["rodando"]:
            return e
        time.sleep(.1)
    raise RuntimeError("não terminou")


r = req("/api/rodar", {"contrato": L, "senha": "segredo123"}, chave)[1]
e = espera()
res = req("/api/caso?id=" + r["id"], chave=chave)[1]
checar(res["ok"] and res["curva"] and all(res["N"].values()) and len(res["resumo"]) == 6, f"montou, calculou e leu ({res['erro']})")
sets = {}
for x in F.LOG:
    if x[0] == "set":
        sets.setdefault(x[1], {})[x[2]] = x[3]
sm = [v for k, v in sets.items() if k.startswith("SoilMat")]
checar([s["SoilModel"] for s in sm] == [CL.MODELOS_SOLO[m]["numero"] for m in VAL], "SoilModel certo em cada camada")
hs = sm[list(VAL).index("HS")]
checar((hs["E50Ref"], hs["EOedRef"], hs["EURRef"], hs["PowerM"], hs["pRef"]) == (4e4, 4e4, 12e4, .5, 100.0) and "ERef" not in hs, "Hardening Soil com os atributos do SoilTest")
checar(sm[3]["G0Ref"] == 12e4 and sm[3]["OCR"] == 2 and sm[4]["lambdaModified"] == .1 and sm[4]["DrainageType"] == "Undrained A" and sm[5]["PhiInter"] == 25, "HS small, Soft Soil e Cam-Clay")
checar(len({s["Identification"] for s in sm}) == 6, "camadas de mesmo nome viram materiais de nomes diferentes")
textos = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in S.RESULTADOS.rglob("*") if p.suffix in (".json", ".csv"))
checar("segredo123" not in textos and "segredo123" not in json.dumps(e), "senha não vai para arquivo nem log")
r2 = req("/api/rodar", {"contrato": L}, chave)[1]
espera()
checar(r2["id"] == r["id"] + "_2", "rodar de novo não apaga o resultado anterior")

# ruptura antes do fim: ainda assim entrega a curva
fase_ini = F.Phase.__init__
F.Phase.__init__ = lambda self, nome: (fase_ini(self, nome), self._p.__setitem__("LogInfo", F.Valor(101)))[0]
r3 = req("/api/rodar", {"contrato": L}, chave)[1]
espera()
res3 = req("/api/caso?id=" + r3["id"], chave=chave)[1]
checar(not res3["ok"] and res3["curva"], "cálculo que não chega ao fim: avisa e mostra a curva até ali")

# o mesmo, com calculate() levantando erro na ruptura
calc_ini = F.Input.calculate
def calc_erro(self):
    raise RuntimeError("calculation failed")
F.Input.calculate = calc_erro
r4 = req("/api/rodar", {"contrato": L}, chave)[1]
espera()
res4 = req("/api/caso?id=" + r4["id"], chave=chave)[1]
checar(not res4["ok"] and res4["curva"], "calculate() com erro na ruptura: ainda mostra a curva até ali")
F.Phase.__init__ = fase_ini
r5 = req("/api/rodar", {"contrato": L}, chave)[1]
e5 = espera()
info5 = json.loads((S.RESULTADOS / r5["id"] / "modelo_info.json").read_text(encoding="utf-8"))
checar(not info5["ok"] and "calculation failed" in info5["erro"], "calculate() com erro e nenhuma fase parada: não dá como calculado")
F.Input.calculate = calc_ini
F.Phase.__init__ = fase_ini
con = S.api.conectar
S.api.conectar = lambda *a: (_ for _ in ()).throw(ConnectionRefusedError("x"))
req("/api/rodar", {"contrato": L}, chave)
checar("não conectei" in espera()["erro"], "PLAXIS fechado: mensagem clara")
S.api.conectar = con

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("(Playwright não instalado: tela não testada)")
else:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH", "/usr/bin/google-chrome"), args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1400, "height": 900})
        erros = []
        pg.on("pageerror", lambda x: erros.append(str(x)))
        pg.goto(U)
        pg.evaluate("c => __app.carregarContrato(c)", L)
        pg.click("#tabs button[data-t=exp]")
        pg.fill("#projNome", "Obra teste")
        pg.fill("#plxSenha", "x")
        antes = len(F.LOG)
        pg.click("#plxRodar")
        pg.wait_for_selector("#plxConfirma:visible")
        checar(len(F.LOG) == antes, "pede confirmação antes de fechar o projeto aberto")
        pg.click("#plxSim")
        pg.wait_for_selector("#gCurva", timeout=20000)
        checar(pg.locator("#res tbody tr").count() == 6 and "Obra_teste" in pg.inner_text("#res h2"), "resultados na tela")
        pg.click("#res tbody tr[data-e=E5]")
        checar(pg.input_value("#selCurva") == "E5" and pg.input_value("#selNormal") == "E5", "clicar na estaca troca os dois gráficos")
        pg.hover("#gCurva svg")
        bx, bd = pg.locator("#gCurva circle").bounding_box(), pg.locator("#gCurva .dica").bounding_box()
        checar("kN" in pg.inner_text("#gCurva .dica") and abs(bx["y"] - bd["y"]) < 60, "dica com o valor junto do ponto")
        if os.environ.get("PRINT"):
            pg.screenshot(path=os.environ["PRINT"])
        n = pg.evaluate("__app.S.elementos.length")
        pg.evaluate("document.activeElement.blur()")
        pg.keyboard.press("Delete")
        checar(pg.evaluate("__app.S.elementos.length") == n, "atalhos da planta desligados com os resultados na frente")
        pg.click("[data-fechar]")
        pg.select_option("#plxCasos", r3["id"])
        pg.wait_for_selector("#res .erro")
        checar("não chegou ao fim" in pg.inner_text("#res .erro"), "abre resultado anterior e explica a parada")
        checar(not erros, f"sem erros de JavaScript {erros}")
        b.close()
srv.shutdown()
tmp.cleanup()
print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
