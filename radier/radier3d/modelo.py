# -*- coding: utf-8 -*-
"""Monta e calcula o radier no PLAXIS 3D, sobre a classe comum de estacas3d (projeto, solo, log e cálculo).

Origem de cada comando:
  [validado]    = já rodou no PLAXIS 3D 2024.2 pelos scripts de sapata/ (surface, plate, surfload, mesh, K0, fases);
  [tutorial]    = log oficial da Bentley, Tutorial 1 (Casos B e C): platemat com "Gamma" e "D3d", extrude do volume
                  escavado, delete da superfície auxiliar, deactivate de Soil_<camada>_Soil_<volume>, pointload + Fz;
  [não testado] = escrito pela documentação (interface sob a placa, refino da placa).

Fases: Initial (K0) -> [Escavação] -> [fases extras da subclasse] -> Radier -> Carga.
O radier estaqueado aproveita esta classe: sobrescreve estruturas_extra() e fases_extra() (ver README).
"""
from __future__ import annotations

import json
import math
import os
import re
import time

from estacas3d.api import ErroPlaxis, achar, ativar, definir, lista, nome_de, opcional, tentar, valor
from estacas3d.modelo import EstacasPlaxis3D


MAX_PONTOS = 40


def material_placa(m, r):
    """platemat elástica isotrópica de um radier de der["radiers"]. m = objeto da classe do modelo."""
    g, log, ident = m.g_i, m.log, f"Radier_{r['nome']}"
    pm = g.platemat()
    definir(log, pm, "Identification", ident, ("MaterialName",))
    definir(log, pm, "MaterialType", "Elastic", ("PlateType",))
    definir(log, pm, "Isotropic", True, ("isotropic",))
    definir(log, pm, "gamma", r["gamma_placa"], ("Gamma",))
    definir(log, pm, "d", r["d"], ("D3d", "D", "Thickness"))
    definir(log, pm, "E1", r["E_kN_m2"], ("E", "Eref"))
    definir(log, pm, "StructNu12", r["nu"], ("nu12", "nu", "Nu12"))
    return pm


def criar_radier(m, r):
    """Cria superfície, placa e, se pedida, a interface de um radier (modo Structures).
    Devolve {"superficie", "placa", "interface"} com os objetos do PLAXIS (interface = None se não houver)."""
    g, log = m.g_i, m.log
    pm = material_placa(m, r)
    sup = lista(tentar(log, f"surface {r['nome']}", lambda: g.surface(*[(x, y, r["z"]) for x, y in r["contorno"]])))
    sup = achar(sup, "Polygon") if len(sup) > 1 else sup[0]
    placa = lista(tentar(log, f"plate {r['nome']}", lambda: g.plate(sup)))[0]
    tentar(log, f"material da placa {r['nome']}",
           lambda: setattr(placa, "Material", pm),
           lambda: g.setmaterial(placa, pm))
    inter = None
    if r["interface"]:
        # contorno anti-horário: normal para cima, então o lado do solo (embaixo) é o negativo
        inter = lista(tentar(log, f"interface sob {r['nome']} [não testado]", lambda: g.neginterface(sup)))[0]
    return {"superficie": sup, "placa": placa, "interface": inter}


def pontos_curva(r):
    """Pontos de curva de um radier: centro, vértices (até 8) e pilares."""
    out = [("centro", *r["centro"])]
    if len(r["contorno"]) <= 8:
        out += [(f"vértice {i + 1}", x, y) for i, (x, y) in enumerate(r["contorno"])]
    for p in r["pilares"]:
        if all(math.dist((p["x"], p["y"]), q[1:]) > 1e-3 for q in out):
            out.append((p["nome"], p["x"], p["y"]))
    return [{"alvo": f"{r['nome']}: {n}", "radier": r["nome"], "ponto": n, "x": x, "y": y, "z": r["z"]} for n, x, y in out]


class RadierPlaxis3D(EstacasPlaxis3D):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.nomes = {"radiers": {}, "cargas": [], "curva": []}
        self.obj = {}            # nome do radier -> objetos de criar_radier()
        self.fase = {}           # nome da fase -> objeto

    # ------------------------------------------------------------------ pontos de extensão (radier estaqueado)
    def estruturas_extra(self, caso, der):
        """Chamado no modo Structures, depois de criar os radiers e antes das cargas."""

    def fases_extra(self, anterior, caso, der):
        """Chamado depois da escavação e antes da fase Radier. Cria fases com nova_fase() e devolve a última."""
        return anterior

    # ------------------------------------------------------------------ etapas
    def nova_fase(self, nome, anterior):
        f = self.g_i.phase(anterior)
        f.Identification = nome
        self.fase[nome] = f
        self.fases.append((nome, f))
        return f

    def projeto_e_solo(self, caso, der):
        g, log, d = self.g_i, self.log, der["dominio"]
        self.etapa("Novo projeto")
        self.s_i.new()
        g.setproperties("Title", caso.get("titulo") or caso["id"], "UnitForce", "kN", "UnitLength", "m",
                        "UnitTime", "day", "WaterWeight", 10.0)
        g.SoilContour.initializerectangular(d["xmin"], d["ymin"], d["xmax"], d["ymax"])
        self.etapa(f"Borehole e {len(der['camadas'])} camada(s); NA em z = {caso['nivel_agua']}")
        bh = g.borehole(d["xmin"], d["ymin"])
        bh.Head = caso["nivel_agua"]
        for c in der["camadas"]:
            g.soillayer(c.get("espessura_modelo", c["espessura"]))
        for i, m in enumerate([self._solo(c) for c in der["camadas"]]):
            tentar(log, f"material da camada {i + 1}",
                   lambda i=i, m=m: setattr(g.Soillayers[i].Soil, "Material", m),
                   lambda i=i, m=m: g.setmaterial(g.Soillayers[i], m))

    def criar_escavacoes(self, der):
        """Volume entre o terreno e a base de cada radier com escavar = true. Guarda o Soil criado, para desativar."""
        g, log = self.g_i, self.log
        self.escavados = []
        for r in der["radiers"]:
            if not (r["escavar"] and r["z"] < 0):
                continue
            topo = lista(g.surface(*[(x, y, 0.0) for x, y in r["contorno"]]))[0]
            res = tentar(log, f"extrude da escavação {r['nome']}", lambda: g.extrude(topo, 0, 0, r["z"]))
            self.escavados.append((r["nome"], achar(res, "Soil")))
            tentar(log, "apagar a superfície auxiliar", lambda: g.delete(topo))

    def criar_radiers(self, der):
        self.etapa(f"{len(der['radiers'])} radier(s) como placa")
        for r in der["radiers"]:
            o = self.obj[r["nome"]] = criar_radier(self, r)
            self.nomes["radiers"][r["nome"]] = {k: nome_de(v) if v is not None else None for k, v in o.items()}

    def criar_cargas(self, der):
        g, log = self.g_i, self.log
        self.etapa(f"{len(der['cargas'])} carga(s)")
        self.cargas = []
        for c in der["cargas"]:
            if c["tipo"] == "distribuida":
                sup = self.obj[c["radier"]]["superficie"]
                carga = lista(tentar(log, f"surfload {c['alvo']}", lambda: g.surfload(sup)))[0]
                definir(log, carga, "sigz", -c["q"])
            else:
                res = lista(tentar(log, f"pointload {c['alvo']}",
                                   lambda: g.pointload((c["x"], c["y"], c["z"])),
                                   lambda: g.pointload(c["x"], c["y"], c["z"])))
                carga = achar(res, "Load") if len(res) > 1 else res[0]
                definir(log, carga, "Fz", -c["F"])
            self.cargas.append(carga)
            self.nomes["cargas"].append(dict(c, objeto=nome_de(carga)))

    def refinar(self, der, refino):
        """CoarsenessFactor da superfície do radier, conferido por leitura (um setattr sem erro pode não valer)."""
        g = self.g_i
        if refino >= 1:
            return
        for r in der["radiers"]:
            nome = self.nomes["radiers"][r["nome"]]["superficie"]

            def aplicar():
                achados = [p for p in g.Polygons if nome_de(p) == nome or nome_de(p).startswith(nome + "_")]
                if not achados:
                    raise ErroPlaxis(f"{nome}: não achei a superfície no modo Mesh")
                for p in achados:
                    definir(self.log, p, "CoarsenessFactor", refino)
                    if abs(float(valor(p.CoarsenessFactor)) - refino) > 1e-6:
                        raise ErroPlaxis(f"{nome}: o fator não ficou em {refino}")
                return True
            if not opcional(self.log, f"refino da malha em {r['nome']} [não testado]", aplicar):
                self.avisos.append(f"radier {r['nome']}: o refino da malha não foi aplicado; confira a malha sob o radier.")

    def malhar(self, der):
        g = self.g_i
        tentar(self.log, "mesh", lambda: g.mesh(der["fator_malha"]), lambda: g.mesh("Coarseness", der["fator_malha"]))

    def marcar_curvas(self, pontos):
        if self.senha is None or not pontos:
            return
        self.etapa(f"{len(pontos)} ponto(s) de curva")

        def marcar():
            from plxscripting.easy import new_server
            porta = self.g_i.selectmeshpoints()
            _, g_o = new_server(self.host, porta, password=self.senha)
            for p in pontos:
                g_o.addcurvepoint("node", p["x"], p["y"], p["z"])
            g_o.update()
            return True
        if opcional(self.log, "pontos de curva", marcar):
            self.nomes["curva"] = pontos

    def desativar_escavado(self, fase):
        """No modo Staged construction o volume vira um pedaço por camada, com nome Soil_1_Soil_2_1 (Soil_2 = volume)."""
        g, log = self.g_i, self.log
        for radier, solo in self.escavados:
            alvo = re.compile(rf"(^|_){re.escape(nome_de(solo))}(_|$)")

            def por_nome():
                pedacos = [s for s in g.Soils if alvo.search(nome_de(s))]
                if not pedacos:
                    raise ErroPlaxis(f"{nome_de(solo)}: nenhum pedaço em Soils")
                for s in pedacos:
                    g.deactivate(s, fase)
                return pedacos
            tentar(log, f"desativar o solo escavado de {radier}", por_nome, lambda: g.deactivate(solo, fase))

    def ativar_radiers(self, fase):
        for nome, o in self.obj.items():
            ativar(self.log, self.g_i, o["placa"], fase, f"radier {nome}")
            if o["interface"] is not None:
                def ativar_interface(o=o):
                    n = nome_de(o["interface"])
                    achados = [i for i in self.g_i.Interfaces if nome_de(i) == n or nome_de(i).startswith(n + "_")]
                    if not achados:
                        raise ErroPlaxis(f"{n}: nada em Interfaces")
                    for i in achados:
                        self.g_i.activate(i, fase)
                    return True
                tentar(self.log, f"activate interface {nome} [não testado]",
                       lambda o=o: self.g_i.activate(o["interface"], fase), ativar_interface)

    # ------------------------------------------------------------------ montagem completa
    def construir(self, caso, der):
        g, log = self.g_i, self.log
        self.projeto_e_solo(caso, der)
        g.gotostructures()
        self.criar_escavacoes(der)
        self.criar_radiers(der)
        self.estruturas_extra(caso, der)
        self.criar_cargas(der)

        self.etapa(f"Malha: fator {der['fator_malha']}")
        g.gotomesh()
        self.refinar(der, caso["modelo"]["refino"])
        self.malhar(der)
        pontos = [p for r in der["radiers"] for p in pontos_curva(r)]
        # o centro de cada radier entra primeiro, para não ficar fora do limite
        self.marcar_curvas(sorted(pontos, key=lambda p: p["ponto"] != "centro")[:MAX_PONTOS])
        if len(pontos) > MAX_PONTOS:
            self.avisos.append(f"curva só nos primeiros {MAX_PONTOS} pontos; os demais saem no mapa do radier.")

        g.gotostages()
        tentar(log, "Initial = K0 procedure",
               lambda: setattr(g.InitialPhase, "DeformCalcType", "K0 procedure"),
               lambda: g.InitialPhase.setproperties("DeformCalcType", "K0 procedure"))
        self.fases, ant = [], g.InitialPhase
        if self.escavados:
            ant = self.nova_fase("Escavação", ant)
            self.desativar_escavado(ant)
        ant = self.fases_extra(ant, caso, der)
        ant = self.nova_fase("Radier", ant)
        self.ativar_radiers(ant)
        f = self.nova_fase("Carga", ant)
        f.Deform.ResetDisplacementsToZero = True
        for c in self.cargas:
            ativar(log, g, c, f, "carga")
        n = int(caso["modelo"]["passos"])
        opcional(log, "passos mínimos", lambda: f.Deform.setproperties("UseDefaultIterationParams", False))
        opcional(log, f"MaxLoadFractionPerStep = 1/{n}", lambda: f.Deform.setproperties("MaxLoadFractionPerStep", 1.0 / n))
        opcional(log, "MaxStepsStored", lambda: f.setproperties("MaxStepsStored", max(2 * n, 100)))
        self.nomes["fases"] = [i for i, _ in self.fases]
        self.etapa("Fases: Initial (K0) -> " + " -> ".join(self.nomes["fases"]))
        return self.fases


CHAVES_RADIER = ("nome", "contorno", "z", "d", "area", "B", "centro", "E_kN_m2", "nu", "gamma", "gamma_placa", "peso_kN",
                 "peso_aplicado_kN", "carga_kN", "q_kPa", "pilares", "interface", "escavar", "ligacao_estacas")


def rodar(s_i, g_i, caso, der, pasta, senha=None, calcular=True, eco=print, classe=RadierPlaxis3D):
    """Monta (e calcula) um caso; grava <id>.p3d e modelo_info.json na pasta. Devolve o info."""
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p3d"))
    m = classe(s_i, g_i, senha=senha, eco=eco)
    info = {"tipo": "radier", "id": caso["id"], "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": False,
            "calculado": False}
    try:
        m.construir(caso, der)
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
        info["ok"] = True
        if calcular:
            info["ok"] = False
            info["fases_calc"], info["t_calc_s"] = m.calcular()
            info["calculado"] = True
            tentar(m.log, "salvar com resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
            ruins = [r for r in info["fases_calc"] if not r["ok"]]
            info["ok"] = not ruins
            if ruins:
                info["erro"] = f"fase {ruins[0]['fase']} sem sucesso (LogInfo {ruins[0]['LogInfo']})"
    except Exception as e:  # noqa: BLE001
        info["ok"] = False
        info["erro"] = f"{type(e).__name__}: {e}"[:3000]
    info["nomes"], info["avisos"], info["cargas"], info["log_api"] = m.nomes, m.avisos, der["cargas"], m.log
    info["radiers"] = [{k: r[k] for k in CHAVES_RADIER} for r in der["radiers"]]
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    return info
