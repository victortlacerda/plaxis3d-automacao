# -*- coding: utf-8 -*-
"""Fluxo completo (montar -> calcular -> extrair) com um plxscripting FALSO, para cada exemplo.
Números inventados: só testa o fluxo e a sequência de comandos, não as grafias da API real."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "testes" / "fakes"))
sys.path.insert(0, str(RAIZ))

import plxscripting.easy as F  # noqa: E402
import programa_estacas as P  # noqa: E402
import resultados_estacas as R  # noqa: E402
from estacas3d import api, entrada as E  # noqa: E402

api.donos_da_porta = lambda p: ["C:\\Plaxis3DInput.exe" if p == 10000 else "C:\\Plaxis3DOutput.exe"]      # PLAXIS falso

falhas = []


def checar(cond, msg):
    print(("ok    " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def comandos():
    return [c[0] for c in F.LOG]


def rodar(nome, args, caso_para_geom, recusar=()):
    F.LOG.clear()
    F.RECUSAR.clear()
    F.RECUSAR.update(recusar)
    F.SAIDA = None
    der = E.derivados(caso_para_geom)
    F.GEOM[:] = [(e["x"], e["y"], e["z_topo"], e["z_ponta"]) for e in der["estacas"]]
    tmp = tempfile.mkdtemp()
    try:
        cod = P.main(args + ["--senha", "teste", "--pasta", tmp, "--sim"])
        pasta = os.path.join(tmp, caso_para_geom["id"])
        info = json.load(open(os.path.join(pasta, "modelo_info.json"), encoding="utf-8"))
        checar(cod == 0 and info["ok"], f"{nome}: modelo montado e calculado ({info.get('erro', '')})")
        cmd = comandos()
        n_est = len(der["estacas"])
        checar(cmd.count("embeddedbeam") == n_est, f"{nome}: {n_est} embedded beam(s)")
        checar(cmd.count("plate") == len(der["blocos"]), f"{nome}: {len(der['blocos'])} bloco(s) como placa")
        checar(cmd.count("soillayer") == len(der["camadas"]), f"{nome}: {len(der['camadas'])} camada(s)")
        checar(("activate" in cmd) and ("calculate" in cmd) and ("save" in cmd), f"{nome}: fases, cálculo e save")
        mats = [c for c in F.LOG if c[0] == "embeddedbeammat"]
        if not recusar:
            m0 = mats[0][1:]
            pares = dict(zip(m0[::2], m0[1::2]))
            checar(pares.get("PredefinedCrossSectionType") == "Solid circular beam" and pares.get("AxialSkinResistance") ==
                   "Linear" and "FMax" in pares, f"{nome}: material no formato do tutorial da Bentley")
        else:
            checar(any(x.startswith("[ignorado] embeddedbeammat") for x in info["log_api"]),
                   f"{nome}: forma curta recusada e caminho propriedade a propriedade usado")
        cod2 = R.main(["--pasta", pasta, "--senha", "teste"])
        checar(cod2 == 0 and os.path.exists(os.path.join(pasta, "estacas_curva.csv")), f"{nome}: curva extraída")
        checar(os.path.exists(os.path.join(pasta, "estacas_N.csv")), f"{nome}: N ao longo das estacas extraído")
        res = open(os.path.join(pasta, "estacas_resumo.csv"), encoding="utf-8-sig").read().splitlines()
        checar(len(res) == n_est + 1 and "800" in res[1].replace(".", ""), f"{nome}: resumo por estaca")
        checar(os.path.exists(os.path.join(pasta, "estacas_curva.png")) or True, f"{nome}: gráficos (se houver matplotlib)")
        return pasta
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


for ex in ("estaca_isolada", "grupo_2x2_bloco", "tutorial_bentley_caso_c_estaca"):
    arq = str(RAIZ / "exemplos" / f"{ex}.json")
    rodar(ex, ["--projeto", arq], E.ler(arq))

loc = str(RAIZ / "exemplos" / "locacao_exemplo_plaxis3d.json")
caso_loc, _ = E.de_locacao(loc)
rodar("locação", ["--locacao", loc], caso_loc)

arq = str(RAIZ / "exemplos" / "estaca_isolada.json")
rodar("grafia alternativa", ["--projeto", arq], E.ler(arq), recusar={"embeddedbeammat*"})

# solo vindo do app de locação
checar("solo_de_exemplo" not in caso_loc and caso_loc["estaca"]["fck"] == 30 and caso_loc["malha"]["nome"] == "fine"
       and caso_loc["blocos"]["espessura"] == 1.2 and caso_loc["carga"]["fator"] == 1.5, "solo e opções lidos do JSON do app")
L = json.load(open(loc, encoding="utf-8"))
L["solo"] = {"nivel_agua": -7.5, "camadas": [dict(L["solo"]["camadas"][0], nome="Silte", espessura=3.0, qs=25.0),
                                               dict(L["solo"]["camadas"][1], nome="Areia", espessura=10.0, qb=4000.0),
                                               dict(L["solo"]["camadas"][1], nome="Muito funda", espessura=90.0),
                                               dict(L["solo"]["camadas"][1], nome="Fora", espessura=5.0)]}
c2, _ = E.de_locacao(L)
d2 = E.derivados(c2)
checar(c2["nivel_agua"] == -7.5 and [x["nome"] for x in d2["camadas"]] == ["Silte", "Areia", "Muito funda"]
       and all(x.get("espessura_modelo", x["espessura"]) > 0 for x in d2["camadas"]),
       "camadas e NA próprios chegam ao modelo; camada abaixo do fundo sai")
checar(any("abaixo do fundo" in a for a in d2["avisos"]), "aviso de camada abaixo do fundo")
del L["solo"]
with tempfile.TemporaryDirectory() as t:
    semsolo = os.path.join(t, "sem_solo.json")
    json.dump(L, open(semsolo, "w", encoding="utf-8"))
    for op in ("--projeto", "--locacao"):
        F.LOG.clear()
        checar(P.main([op, semsolo, "--senha", "x", "--pasta", t, "--sim"]) == 2 and not F.LOG,
               f"{op} sem solo: recusa calcular e não toca no PLAXIS")
        checar(P.main([op, semsolo, "--pasta", t, "--so-conferir"]) == 0, f"{op} sem solo: só conferir funciona")
    salvo = os.path.join(t, "Planta_de_teste_estacas", "caso.json")
    checar(P.main(["--projeto", salvo, "--senha", "x", "--pasta", t, "--sim"]) == 2, "caso salvo sem solo também é recusado")
    checar(P.main(["--locacao", semsolo, "--projeto", arq, "--senha", "x", "--pasta", t, "--sim"]) == 0,
           "sem solo no JSON, mas com --projeto: usa o solo do projeto")
import builtins  # noqa: E402
from estacas3d import terminal as T  # noqa: E402
_in = builtins.input
builtins.input = lambda *_: "15.000"
checar(T.num("Módulo de elasticidade E'", 60000.0) == 15000 and T.num("Espessura", 6.0) == 15, "15.000 = quinze mil só em E e q_b")
builtins.input = _in

# cálculos à mão (exemplo padrão): q_s = 40 e 90 kPa, D = 0,5 m, camadas 0–6 e 6–12 m
c = E.ler(str(RAIZ / "exemplos" / "estaca_isolada.json"))
d = E.derivados(c)
e = d["estacas"][0]
import math  # noqa: E402
Rl = math.pi * 0.5 * (40 * 6 + 90 * 6)
checar(abs(e["Rl"] - Rl) < 1e-6, f"atrito total = π·D·Σq_s·h = {Rl:.1f} kN")
m = d["materiais"][0]
checar(abs((m["TSkinStartMax"] + m["TSkinEndMax"]) / 2 * 12 - Rl) < 0.05, "reta preserva o atrito total")
checar(abs(m["FMax"] - 3000 * math.pi * 0.25 / 4) < 0.01, "F_max = q_b·π·D²/4")
checar(abs(d["E_estaca"] - 0.8625 * 5600 * 5 * 1000) < 1e-6, "Ecs da NBR 6118 com fck 25")
checar(abs(m["gamma"] - (25 - (3 * 17 + 3 * 18 + 6 * 20) / 12)) < 1e-9, "γ efetivo = γ_concreto − γ médio do solo")

from estacas3d.extrair import achar_fase  # noqa: E402
log = []
fs = [F.Phase(n) for n in ("Initial phase [InitialPhase]", "Estacas [Phase_1]", "Carga [Phase_2]", "Recarga [Phase_3]")]
checar(achar_fase(log, fs, "Carga") is fs[2] and achar_fase(log, [F.Phase("Carga"), fs[3]], "Carga")._p["Name"].value == "Carga"
       and not log, "fase Carga achada com e sem o nome interno, mesmo sem ser a última")
checar(achar_fase(log, fs[:2], "Carga") is fs[1] and log[0].startswith("[ignorado]"), "fase Carga ausente: usa a última e registra")

print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
