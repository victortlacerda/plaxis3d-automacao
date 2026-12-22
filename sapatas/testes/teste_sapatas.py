# -*- coding: utf-8 -*-
"""Sapatas de ponta a ponta com o plxscripting FALSO: contas, comandos enviados, leitura, servidor e tela (se houver
Playwright). Os números do Output são inventados: testa o fluxo, não as grafias da API nem o PLAXIS."""
import copy
import json
import math
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ.parent / "estacas" / "testes" / "fakes"), str(RAIZ)]
import plxscripting.easy as F  # noqa: E402
from sapatas3d import entrada as E, extrair as X, servidor as SV  # noqa: E402
import programa_sapatas as P  # noqa: E402

falhas = []


def checar(cond, msg):
    print(("ok    " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def recusa(contrato, trecho, msg):
    try:
        E.derivados(E.de_locacao(contrato)[0])
        checar(False, msg)
    except ValueError as e:
        checar(trecho in str(e), f"{msg} ({e})")


# ---------------------------------------------------------------------- Output falso das placas
# recalque(centro) = K[sapata] * m / (1 - 0,6 m) mm, girando 1 mm/m em x; M11 = -100 m, M22 = 50 m
SAP, K, TROCA, MMAX = [], {}, [False], [1.0]


def rec(nome, m):
    return K[nome] * m / (1 - 0.6 * m)


def qual(x, y):
    return min(SAP, key=lambda s: math.hypot(s["x"] - x, s["y"] - y))


def curva(self, no, passo, tipo):
    s = qual(*no.xyz[:2])
    if TROCA[0]:
        s = SAP[(SAP.index(s) + 1) % len(SAP)]
    return -rec(s["nome"], float(passo.Reached.SumMstage)) / 1000


def resultados(self, passo, tipo, loc):
    m, out = float(passo.Reached.SumMstage), []
    for s in SAP:
        a = math.radians(s["rot_graus"])
        for u in (-.5, -.25, 0, .25, .5):
            for v in (-.5, 0, .5):
                x = s["x"] + u * s["L"] * math.cos(a) - v * s["W"] * math.sin(a)
                y = s["y"] + u * s["L"] * math.sin(a) + v * s["W"] * math.cos(a)
                out.append({"X": x, "Y": y, "Z": s["cz"], "Uz": -(rec(s["nome"], m) + m * (x - s["x"])) / 1000,
                            "M11": -100 * m, "M22": 50 * m}[tipo.split(".")[-1]])
    return out


saida0 = F.Output.__init__


def saida(self, entrada):
    saida0(self, entrada)
    self.ResultTypes._p["Plate"] = F.Tipos("Plate", ["X", "Y", "Z", "Uz", "M11", "M22"])
    passos = [F.Obj(f"Step_{i}", Reached=F.Obj("Reached", SumMstage=F.Valor(MMAX[0] * i / 20))) for i in range(1, 21)]
    for f in self.Phases:
        f._p["Steps"] = F.Valor(passos)


def malha(self):
    self._cmd("gotomesh")
    for n in [n for n in self.objs if n.startswith("Polygon_")]:
        o = F.Obj(n + "_1", CoarsenessFactor=F.Valor(0.5))
        o._p["echo"] = lambda o=o: f"{o}\n  CoarsenessFactor: {o.CoarsenessFactor}"
        # um refino que não "pega" quando recusado, como já aconteceu no PLAXIS real
        if "refino" in F.RECUSAR:
            o._p["echo"] = lambda: "CoarsenessFactor: 0.5"
        self.objs[n + "_1"] = o



F.Obj.echo = lambda self: self._p["echo"]() if "echo" in self._p else ", ".join(sorted(self._p))
F.Output.__init__, F.Output.getcurveresults, F.Output.getresults, F.Input.gotomesh = saida, curva, resultados, malha


def ler(n):
    return json.load(open(RAIZ / "exemplos" / n, encoding="utf-8"))


L = ler("quatro_sapatas_plaxis3d.json")
SAP[:] = E.de_locacao(L)[0]["sapatas"]
K.update({"S1": 10.0, "S2": 20.0, "S3": 12.0, "S4": 16.0})

# ---------------------------------------------------------------------- contas
caso, _ = E.de_locacao(L)
d = E.derivados(caso)
s = {x["nome"]: x for x in d["sapatas"]}
checar(abs(s["S1"]["q"] - 3 * 350 / 1.8 ** 2) < 1e-9 and abs(s["S1"]["q_servico"] - 350 / 1.8 ** 2) < 1e-9, "tensão = fator × carga / área")
checar(abs({m["nome"]: m for m in d["materiais"]}[s["S1"]["material"]]["gamma"] - (25 - 17)) < 1e-9, "sapata enterrada: γ = concreto − solo")
checar(E.derivados(E.ler(RAIZ / "exemplos" / "sapata_isolada_plaxis3d.json")[0])["materiais"][0]["gamma"] == 25, "sapata na superfície: γ do concreto inteiro")
c2 = dict(cams=E.EE.camadas_com_cotas(caso, 12), na=-0.75, gamma_concreto=25.0)
checar(abs(E.peso_liquido({"d": .5, "cz": -1.0}, **c2) - (25 - (17 + 18) / 2)) < 1e-9, "nível d'água no meio da espessura: média de γ natural e saturado")
checar(d["dominio"]["profundidade"] == math.ceil(1.5 + 4 * 2.4) and abs(d["dominio"]["xmin"] - (-.9 - 7.2)) < 1e-9, "domínio automático")
checar(E.dentro(s["S4"], 5 + 1.15 * math.cos(math.pi / 6), 5 + 1.15 * math.sin(math.pi / 6)) and not E.dentro(s["S4"], 5, 6.15), "ponto dentro da sapata girada")
checar(X.interpolar([(0, 0), (100, 10), (200, 30)], 150) == 20 and X.interpolar([(0, 0), (100, 10)], 150) is None, "interpolação; alvo não atingido fica vazio")

checar("SOLO DE EXEMPLO" in d["avisos"][0] and not any("EXEMPLO" in a for a in E.derivados(dict(caso, camadas=[dict(c, E=c["E"] + 1) for c in caso["camadas"]]))["avisos"]), "solo de exemplo: avisa só quando é ele")

# ---------------------------------------------------------------------- recusas
def muda(f):
    c = copy.deepcopy(L)
    f(c)
    return c


recusa(muda(lambda c: c.pop("solo")), "falta o solo", "sem solo: recusa")
recusa(muda(lambda c: c.update(sapatas=[])), "não há sapatas", "sem sapatas: recusa")
recusa(muda(lambda c: [x.update(carga_kN=0) for x in c["sapatas"]]), "nenhuma sapata tem carga", "sem carga: recusa")
recusa(muda(lambda c: c["sapatas"][1].update(x=1.5)), "se sobrepõem", "sapatas sobrepostas: recusa")
recusa(muda(lambda c: c["sapatas"][1].update(cz=.5)), "acima do terreno", "acima do terreno: recusa")
recusa(muda(lambda c: c["sapatas"][1].update(nome="S1")), "repetido", "nome repetido: recusa")
recusa(muda(lambda c: c.update(modelo_sapatas={"fator_carga": .5})), "fator", "fator menor que 1: recusa")
recusa(muda(lambda c: c.update(dominio_sugerido={"xmin": 0, "xmax": 10, "ymin": -9, "ymax": 15, "profundidade": 10})), "fora do domínio", "fora do domínio: recusa")
E.derivados(E.de_locacao(muda(lambda c: c["sapatas"][1].update(x=2.0)))[0])
checar(True, "sapatas só encostadas: aceita")

# ---------------------------------------------------------------------- linha de comando: comandos e resultados
tmp = tempfile.TemporaryDirectory()
T = Path(tmp.name)


def roda(contrato, *args):
    F.LOG.clear()
    F.SAIDA = None
    arq = T / "caso_plaxis3d.json"
    json.dump(contrato, open(arq, "w", encoding="utf-8"))
    cod = P.main([str(arq), "--senha", "segredo123", "--pasta", str(T / "cli"), *args])
    pasta = max((T / "cli").iterdir(), key=lambda p: p.stat().st_mtime_ns)
    return cod, json.load(open(pasta / "resultado.json", encoding="utf-8")), pasta


cod, r, pasta = roda(L)
cmd = [c[0] for c in F.LOG]
sets = {}
for x in F.LOG:
    if x[0] == "set":
        sets.setdefault(x[1], {})[x[2]] = x[3]
checar(cod == 0 and r["ok"] and not r["parou"] and r["erro"] is None, f"montou, calculou e leu ({r['erro']})")
checar([cmd.count(k) for k in ("surface", "plate", "surfload", "soillayer", "platemat")] == [4, 4, 4, 2, 2], "4 superfícies, placas e cargas; 2 camadas; 2 materiais")
sup = [c[1:] for c in F.LOG if c[0] == "surface"]
checar(all(math.dist(p[:2], q) < 1e-9 for p, q in zip(sup[3], reversed(SAP[3]["cantos"]))) and sup[3][0][2] == -1.5, "sapata girada: cantos e cota certos")
checar([round(sets[f"SurfaceLoad_{i}"]["sigz"], 6) for i in range(1, 5)] == [round(-x["q"], 6) for x in d["sapatas"]], "cada carga na sua sapata, para baixo")
checar(all(sets[f"Polygon_{i}_1"]["CoarsenessFactor"] == .25 for i in range(1, 5)), "refino em todas as sapatas")
checar(cmd.index("gotomesh") < cmd.index("mesh") < cmd.index("selectmeshpoints") < cmd.index("gotostages") < cmd.index("calculate"), "ordem dos modos")
at = [(str(c[1]), str(c[2])) for c in F.LOG if c[0] == "activate"]
checar(at == [(f"Plate_{i}", "Phase_1") for i in range(1, 5)] + [(f"SurfaceLoad_{i}", "Phase_2") for i in range(1, 5)], "placas na fase Sapatas, cargas na fase Carga")
R = {x["sapata"]: x for x in r["resumo"]}
m0, m1 = 6 / 20, 7 / 20
t = (1 / 3 - m0) / (m1 - m0)
esp = {k: (1 - t) * rec(k, m0) + t * rec(k, m1) for k in K}
checar(all(abs(R[k]["recalque_mm"] - esp[k]) < 1e-6 for k in K), "recalque em serviço interpolado em ΣMstage = 1/3")
checar(all(abs(x["giro_mm_m"] - 1 / 3) < 1e-6 and abs(x["M11_kNm_m"] + 100 / 3) < 1e-6 and abs(x["M22_kNm_m"] - 50 / 3) < 1e-6 for x in R.values()), "giro e momentos em serviço")
checar(R["S1"]["F_10pctB_kN"] is None and R["S2"]["F_25mm_kN"] is not None and abs(X.interpolar([(p["carga_kN"], p["recalque_mm"]) for p in r["curva"] if p["ponto"] == "S2"], R["S2"]["F_25mm_kN"]) - 25) < 1e-6, "critérios de 25 mm e 10 % de B")
checar({r["distorcao"]["a"], r["distorcao"]["b"]} == {"S1", "S2"} and abs(r["distorcao"]["mm_por_m"] - (esp["S2"] - esp["S1"]) / 5) < 1e-6, "maior distorção entre sapatas")
checar(not any("não bate" in a or "não vieram" in a for a in r["avisos"]) and abs(r["fator_atingido"] - 3) < 1e-9, "curva confere com a placa; fator atingido")
checar((pasta / "sapatas_curva.csv").is_file() and len((pasta / "sapatas_resumo.csv").read_text(encoding="utf-8-sig").splitlines()) == 5, "arquivos CSV")
checar("segredo123" not in "".join(p.read_text(encoding="utf-8", errors="ignore") for p in pasta.iterdir() if p.suffix in (".json", ".csv")), "senha não vai para arquivo")

TROCA[0] = True
checar(any("não bate" in a for a in roda(L)[1]["avisos"]), "curva ligada à sapata errada: avisa")
TROCA[0] = False
F.RECUSAR.add("refino")
checar(any("refino da malha não foi confirmado" in a for a in roda(L)[1]["avisos"]), "refino que não pega: avisa")
F.RECUSAR.clear()
r0 = roda(muda(lambda c: c["sapatas"][0].update(carga_kN=0)))[1]
checar(r0["ok"] and [c[0] for c in F.LOG].count("surfload") == 3 and r0["resumo"][0]["recalque_mm"] is not None and r0["resumo"][0]["F_25mm_kN"] is None, "sapata sem carga: só peso próprio, com recalque lido na placa")
checar(roda(L, "--so-montar")[1]["calculado"] is False and "calculate" not in [c[0] for c in F.LOG], "só montar: não calcula")

# solo rompe antes do fator: calculate() levanta erro, a fase Carga acusa, e os resultados saem até ali
fase0, calc0 = F.Phase.__init__, F.Input.calculate


def fase(self, nome, ruim="Phase_2"):
    fase0(self, nome)
    if nome == ruim:
        self._p["LogInfo"] = F.Valor(101)


def calcula(self):
    self._cmd("calculate")
    raise RuntimeError("Phase_2 failed")


F.Phase.__init__, F.Input.calculate, MMAX[0] = fase, calcula, .8
r1 = roda(L)[1]
checar(r1["ok"] and r1["parou"] and abs(r1["fator_atingido"] - 2.4) < 1e-9 and r1["resumo"][0]["recalque_mm"] is not None, "parou em 2,4 × serviço: mostra curva e recalques")
MMAX[0] = .3
r2 = roda(L)[1]
checar(r2["parou"] and r2["fator_atingido"] < 1 and all(x["recalque_mm"] is None for x in r2["resumo"]), "parou antes do serviço: não inventa recalque")
MMAX[0] = 1.0
F.Phase.__init__ = lambda self, nome: fase(self, nome, "Phase_1")
checar("peso próprio" in roda(L)[1]["erro"], "falha na fase Sapatas: erro, sem resultado")
F.Phase.__init__ = fase0
checar("recusou o cálculo" in roda(L)[1]["erro"], "cálculo recusado com fases sem erro: não dá como calculado")
F.Input.calculate = calc0

# ---------------------------------------------------------------------- servidor
os.environ.pop("PLAXIS_PASSWORD", None)
srv, porta, trab = SV.criar(18790, raiz=T)
threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{porta}"


def req(rota, corpo=None, chave=None, host=None):
    q = urllib.request.Request(U + rota, data=json.dumps(corpo).encode() if corpo is not None else None)
    for k, v in (("X-Chave", chave), ("Host", host)):
        if v:
            q.add_header(k, v)
    try:
        with urllib.request.urlopen(q, timeout=10) as x:
            t = x.read().decode("utf-8")
            return x.status, (json.loads(t) if "json" in x.headers["Content-Type"] else t)
    except urllib.error.HTTPError as e:
        return e.code, None


def espera():
    for _ in range(600):
        e = req("/api/estado", chave=chave)[1]
        if not e["rodando"]:
            return e
        time.sleep(.05)
    raise RuntimeError("não terminou")


pag = req("/")[1]
chave = pag.split('__LOCAL__ = "')[1].split('"')[0]
F.LOG.clear()
checar(req("/api/rodar", {"contrato": L, "senha": "x"})[0] == 403 and not F.LOG and req("/", host="outro.com")[0] == 403, "sem a chave ou de outro endereço: recusa")
checar("falta o solo" in req("/api/rodar", {"contrato": muda(lambda c: c.pop("solo")), "senha": "x"}, chave)[1]["erro"], "servidor sem solo: recusa")
checar("senha" in req("/api/rodar", {"contrato": L}, chave)[1]["erro"], "sem senha: pede")
i1 = req("/api/rodar", {"contrato": L, "senha": "segredo123"}, chave)[1]["id"]
espera()
checar(req("/api/caso?id=" + i1, chave=chave)[1]["ok"] and (T / "resultados" / i1).is_dir(), "roda pelo servidor e grava na pasta das sapatas")
i2 = req("/api/rodar", {"contrato": L}, chave)[1]["id"]
espera()
checar(i2 == i1 + "_2", "rodar de novo não apaga o anterior")
con = SV.api.conectar
SV.api.conectar = lambda *a: (_ for _ in ()).throw(ConnectionRefusedError("x"))
req("/api/rodar", {"contrato": L}, chave)
checar("não conectei" in espera()["erro"], "PLAXIS fechado: mensagem clara")
SV.api.conectar = con

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("(Playwright não instalado: tela não testada)")
else:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH", "/usr/bin/google-chrome"), args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1400, "height": 950})
        erros = []
        pg.on("pageerror", lambda x: erros.append(str(x)))
        pg.goto(U)
        pg.evaluate("c => __app.carregarContrato(c)", L)
        pg.click("#tabs button[data-t=solo]")
        checar(pg.locator("#mod_fck").is_hidden() and pg.locator("#sap_fator_carga").is_visible() and pg.locator("#cam0_qs").is_hidden(), "painel das sapatas no lugar do das estacas")
        pg.fill("#sap_fator_carga", "2,5")
        pg.press("#sap_fator_carga", "Tab")
        ct = pg.evaluate("contrato()")
        checar(ct["modelo_sapatas"]["fator_carga"] == 2.5 and ct["dominio_sugerido"]["profundidade"] == 12, "opções e domínio no contrato")
        SAP[:] = E.de_locacao(ct)[0]["sapatas"]          # o app muda a origem local
        if os.environ.get("PRINT"):
            pg.screenshot(path=os.environ["PRINT"] + "_solo.png")
        pg.click("#tabs button[data-t=exp]")
        checar(pg.locator("#warns li").count() == 1 and "SOLO DE EXEMPLO" in pg.inner_text("#warns"), "conferências: só o aviso de solo de exemplo, sem ruído de estaca")
        pg.fill("#projNome", "Obra teste")
        pg.click("#plxConferir")
        pg.wait_for_selector("#res pre")
        checar("até 2,5 ×" in pg.inner_text("#res pre"), "conferir mostra o resumo")
        pg.click("[data-fechar]")
        pg.click("#plxRodar")
        pg.wait_for_selector("#plxConfirma:visible")
        pg.click("#plxSim")
        pg.wait_for_selector("#gCurva", timeout=20000)
        checar(pg.locator("#res tbody tr").count() == 4 and pg.locator("#gMapa polygon").count() == 4 and "Obra_teste" in pg.inner_text("#res h2"), "resultados na tela")
        checar("–" not in pg.inner_text("#res tbody") and pg.locator("#res .warns li").count() == 2, "tabela completa, sem aviso sobrando")
        pg.click("#gMapa polygon[data-s=S4]")
        checar(pg.input_value("#selCurva") == "S4" and "S4" in pg.inner_text("#res tr.on"), "clicar na planta escolhe a sapata")
        if os.environ.get("PRINT"):
            pg.screenshot(path=os.environ["PRINT"] + "_res.png", full_page=True)
        pg.evaluate("r => mostrarResultado(r)", dict(r1, id="parou"))
        checar("chegou a 2,40 ×" in pg.inner_text("#res .erro") and "não atingida" in pg.inner_text("#res table"), "explica a parada antes do múltiplo")
        if os.environ.get("PRINT"):
            pg.screenshot(path=os.environ["PRINT"] + "_parou.png")
        pg.evaluate("r => mostrarResultado(r)", dict(r2, id="antes"))
        checar("antes da carga de serviço" in pg.inner_text("#res .erro"), "explica a parada antes do serviço")
        pg.click("[data-fechar]")
        pg.click("#tabs button[data-t=el]")
        pg.keyboard.press("e")
        pg.mouse.click(900, 200)
        checar("estacas da planta não entram" in pg.evaluate("conferencias().join(' ')"), "estaca na planta: avisa que não entra")
        checar(not erros, f"sem erros de JavaScript {erros}")
        b.close()
srv.shutdown()
tmp.cleanup()
print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
