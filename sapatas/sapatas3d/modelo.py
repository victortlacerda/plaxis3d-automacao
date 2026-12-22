# -*- coding: utf-8 -*-
"""Monta, calcula e salva o modelo com todas as sapatas no PLAXIS 3D. Cada sapata é uma placa elástica na cota da base.

  [validado]    = receita que já rodou no PLAXIS 3D 2024.2 com UMA sapata na superfície e uma camada (sapata/ deste
                  repositório): projeto, borehole, soilmat MC, surface, platemat, plate, surfload, CoarsenessFactor do
                  polígono, mesh, ponto de curva, fases, passo máximo, cálculo;
  [não testado] = várias sapatas no mesmo modelo, sapata girada ou enterrada, várias camadas, vários pontos de curva.
O solo (modelos constitutivos), o log dos comandos e a leitura das fases vêm de estacas3d/modelo.py.
"""
from __future__ import annotations

import json
import os
import re
import time

from estacas3d.api import ativar, definir, lista, nome_de, opcional, tentar
from estacas3d.modelo import EstacasPlaxis3D

MAX_CURVAS = 20


class SapatasPlaxis3D(EstacasPlaxis3D):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.nomes = {"sapatas": {}, "materiais": {}, "curva": []}
        self.calculo_recusado = False

    def _mat_sapata(self, m):
        g, log = self.g_i, self.log
        pm = g.platemat()
        definir(log, pm, "Identification", m["nome"], ("MaterialName",))
        definir(log, pm, "MaterialType", "Elastic", ("PlateType",))
        definir(log, pm, "Isotropic", True, ("isotropic",))
        definir(log, pm, "gamma", m["gamma"], ("Gamma",))
        definir(log, pm, "d", m["d"], ("D", "Thickness"))
        definir(log, pm, "E1", m["E"], ("E", "Eref"))
        definir(log, pm, "StructNu12", m["nu"], ("nu12", "nu", "Nu12"))
        return pm

    def _refinar(self, poly, nome, valor):
        """No modo Mesh o refino fica em Polygon_N_1, não em Polygon_N (visto no PLAXIS real, ver sapata/).
        Só vale se o echo do servidor devolver o valor pedido."""
        g, n = self.g_i, nome_de(poly)

        def aplicar(alvo):
            obj = getattr(g, alvo)
            obj.CoarsenessFactor = valor
            lidos = re.findall(r"CoarsenessFactor[^0-9\n]*([0-9.]+(?:[eE][-+]?\d+)?)", str(getattr(g, alvo).echo()))
            if not lidos or any(abs(float(x) - valor) > 1e-9 for x in lidos):
                raise RuntimeError(f"{alvo}: refino não confirmado (lido {lidos})")
            return True
        return opcional(self.log, f"refino {nome}", lambda: aplicar(n + "_1"), lambda: aplicar(n))

    def construir(self, caso, der):
        g, log, d, m = self.g_i, self.log, der["dominio"], caso["modelo"]
        self.etapa("Novo projeto")
        self.s_i.new()
        g.setproperties("Title", caso["titulo"], "UnitForce", "kN", "UnitLength", "m", "UnitTime", "day",
                        "WaterWeight", 10.0)
        g.SoilContour.initializerectangular(d["xmin"], d["ymin"], d["xmax"], d["ymax"])

        self.etapa(f"Solo: {len(der['camadas'])} camada(s), NA em z = {caso['nivel_agua']}")
        bh = g.borehole(d["xmin"], d["ymin"])
        bh.Head = caso["nivel_agua"]
        for c in der["camadas"]:
            g.soillayer(c.get("espessura_modelo", c["espessura"]))
        for i, mat in enumerate([self._solo(c) for c in der["camadas"]]):
            tentar(log, f"material da camada {i + 1}",
                   lambda i=i, mat=mat: setattr(g.Soillayers[i].Soil, "Material", mat),
                   lambda i=i, mat=mat: g.setmaterial(g.Soillayers[i], mat))

        self.etapa(f"{len(der['sapatas'])} sapata(s) como placa")
        g.gotostructures()
        mats = {x["nome"]: self._mat_sapata(x) for x in der["materiais"]}
        self.nomes["materiais"] = {k: nome_de(v) for k, v in mats.items()}
        polis, placas, cargas = [], [], []
        for s in der["sapatas"]:
            # mesma ordem de vértices da sapata validada
            poly = lista(g.surface(*[(x, y, s["cz"]) for x, y in reversed(s["cantos"])]))[0]
            placa = lista(g.plate(poly))[0]
            placa.Material = mats[s["material"]]
            polis.append(poly)
            placas.append(placa)
            nomes = {"superficie": nome_de(poly), "placa": nome_de(placa)}
            if s["F"] > 0:
                carga = lista(tentar(log, f"surfload {s['nome']}", lambda poly=poly: g.surfload(poly)))[0]
                definir(log, carga, "sigz", -s["q"])
                cargas.append((s["nome"], carga))
                nomes["carga"] = nome_de(carga)
            self.nomes["sapatas"][s["nome"]] = nomes

        self.etapa(f"Malha {m['malha']} (fator {der['fator_malha']}), refino {m['refino']} nas sapatas")
        g.gotomesh()
        if m["refino"] < 1:
            sem = [s["nome"] for s, p in zip(der["sapatas"], polis) if not self._refinar(p, s["nome"], m["refino"])]
            if sem:
                self.avisos.append(f"o refino da malha não foi confirmado em {', '.join(sem[:8])}{'…' if len(sem) > 8 else ''}: "
                                   "a capacidade de carga pode sair superestimada. Confira o CoarsenessFactor no modo Mesh.")
        tentar(log, "mesh", lambda: g.mesh(der["fator_malha"]), lambda: g.mesh("Coarseness", der["fator_malha"]))

        pontos = [{"alvo": s["nome"], "x": s["x"], "y": s["y"], "z": s["cz"]} for s in der["sapatas"][:MAX_CURVAS]]
        self.etapa(f"{len(pontos)} ponto(s) de curva no centro das sapatas")

        def _curva():
            from plxscripting.easy import new_server
            s_o, g_o = new_server(self.host, g.selectmeshpoints(), password=self.senha)
            for p in pontos:
                g_o.addcurvepoint("node", p["x"], p["y"], p["z"])
            g_o.update()
            return True
        if opcional(log, "pontos de curva", _curva):
            self.nomes["curva"] = pontos

        self.etapa("Fases: Initial (K0) -> Sapatas -> Carga")
        g.gotostages()
        tentar(log, "Initial = K0 procedure",
               lambda: setattr(g.InitialPhase, "DeformCalcType", "K0 procedure"),
               lambda: g.InitialPhase.setproperties("DeformCalcType", "K0 procedure"))
        f1 = g.phase(g.InitialPhase)
        f1.Identification = "Sapatas"
        f1.Deform.ResetDisplacementsToZero = True
        for s, p in zip(der["sapatas"], placas):
            ativar(log, g, p, f1, f"placa {s['nome']}")
        f2 = g.phase(f1)
        f2.Identification = "Carga"
        f2.Deform.ResetDisplacementsToZero = True          # recalque só da carga, sem o peso próprio
        for nome, c in cargas:
            ativar(log, g, c, f2, f"carga {nome}")
        n = int(m["passos"])
        opcional(log, "UseDefaultIterationParams", lambda: f2.Deform.setproperties("UseDefaultIterationParams", False))
        opcional(log, f"MaxLoadFractionPerStep = 1/{n}",
                 lambda: f2.Deform.setproperties("MaxLoadFractionPerStep", 1.0 / n))
        opcional(log, "MaxStepsStored", lambda: f2.setproperties("MaxStepsStored", max(3 * n, 100)))
        self.fases = [("Sapatas", f1), ("Carga", f2)]
        return self.fases

    def calcular(self):
        """Como em estacas3d, mas uma fase que não chega ao fim (o solo rompe antes do fator pedido) é resultado
        esperado aqui: se calculate() levantar erro por isso, segue para o LogInfo das fases."""
        t0 = time.time()
        self.etapa("Calculando")
        self.calculo_recusado = opcional(self.log, "calculate", lambda: (self.g_i.calculate(), True)[1]) is None
        res = []
        for ident, f in self.fases:
            info = opcional(self.log, f"LogInfo {ident}", lambda f=f: str(getattr(f.LogInfo, "value", f.LogInfo)).strip())
            if info is None:
                self.avisos.append(f"não consegui ler se a fase {ident} terminou bem; confira no PLAXIS.")
            res.append({"fase": ident, "LogInfo": info, "ok": info in (None, "0")})
        return res, round(time.time() - t0, 1)


def rodar(s_i, g_i, caso, der, pasta, senha=None, calcular=True, eco=print):
    """Monta (e calcula) o caso; grava modelo_info.json. info["ok"] = as fases até a Carga terminaram;
    info["parou"] = a fase Carga começou e não chegou ao fator pedido."""
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p3d"))
    m = SapatasPlaxis3D(s_i, g_i, senha=senha, eco=eco)
    info = {"id": caso["id"], "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": False, "parou": False,
            "calculado": False}

    def salvar():
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
    try:
        m.construir(caso, der)
        salvar()
        if calcular:
            info["fases_calc"], info["t_calc_s"] = m.calcular()
            f1, f2 = info["fases_calc"]
            if not f1["ok"]:
                info["erro"] = f"a fase Sapatas (só peso próprio) não terminou (LogInfo {f1['LogInfo']}); confira o solo e a malha"
            elif m.calculo_recusado and f2["ok"]:
                info["erro"] = "o PLAXIS recusou o cálculo: " + next(x for x in m.log if x.startswith("[ignorado] calculate"))[:400]
            else:
                info["ok"] = info["calculado"] = True
                info["parou"] = not f2["ok"]
            salvar()
        else:
            info["ok"] = True
    except Exception as e:  # noqa: BLE001
        info["erro"] = f"{type(e).__name__}: {e}"[:3000]
    info["nomes"], info["avisos"], info["sapatas"] = m.nomes, m.avisos, der["sapatas"]
    info["fator"] = caso["modelo"]["fator_carga"]
    info["cargas"] = [{"alvo": s["nome"], "F": s["F"]} for s in der["sapatas"]]
    info["log_api"] = m.log
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    return info
