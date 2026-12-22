# -*- coding: utf-8 -*-
"""Monta, calcula e salva o modelo de estacas no PLAXIS 3D (embedded beam).

Origem de cada comando (para saber o que já rodou no PLAXIS real):
  [validado]  = receita já validada no PLAXIS 3D 2024.2 pelos scripts de sapata/ deste repositório
                (projeto, contorno, borehole, 1 camada, soilmat MC, surface, plate, surfload, mesh, curve point,
                K0, phase, ResetDisplacementsToZero, MaxLoadFractionPerStep, calculate, save);
  [tutorial]  = identificador copiado do log de comandos oficial da Bentley, Tutorial 1 Caso C
                ("Pile-raft foundation"): embeddedbeam, embeddedbeammat e suas propriedades, setmaterial do
                embedded beam, pointload + Fz, activate EmbeddedBeams/PointLoads;
  [não testado] = escrito pela documentação; cada um tenta as grafias conhecidas e grava no log qual funcionou.
Todos os passos ficam em modelo_info.json (log_api), para corrigir grafias depois da primeira rodada real.
"""
from __future__ import annotations

import json
import os
import time

from .api import ErroPlaxis, achar, ativar, definir, lista, nome_de, opcional, tentar, valor
from .contrato_locacao import DRENAGENS, MODELOS_SOLO

# campo do contrato -> atributo do material no Input (o 1º é o confirmado no PLAXIS 3D 2024.2, ver soiltest/docs)
ATRIBUTOS = {
    "E": ("ERef", "Eref", "E"), "nu": ("nu",), "c": ("cRef", "cref", "c"), "phi": ("phi", "phi_ref"), "psi": ("psi",),
    "E50": ("E50Ref", "E50ref"), "Eoed": ("EOedRef", "EoedRef"), "Eur": ("EURRef", "EurRef"), "m": ("PowerM", "powerm"),
    "nu_ur": ("nuUR", "nuur"), "pref": ("pRef", "pref"), "G0": ("G0Ref", "G0ref"), "gamma07": ("gamma07",),
    "lambda_mod": ("lambdaModified",), "kappa_mod": ("kappaModified",), "lambda": ("lambda",), "kappa": ("kappa",),
    "M": ("M",), "e_init": ("eInit",), "phi_inter": ("PhiInter",), "OCR": ("OCR",),
}


class EstacasPlaxis3D:
    def __init__(self, s_i, g_i, senha=None, host="localhost", log=None, eco=print):
        self.s_i, self.g_i = s_i, g_i
        self.senha, self.host = senha, host
        self.log = log if log is not None else []
        self.eco = eco
        self.nomes = {"estacas": {}, "blocos": {}, "cargas": [], "materiais": {}, "curva": []}
        self.fases = []
        self.avisos = []
        self.nomes_solo = set()

    def etapa(self, msg):
        self.log.append(">>> " + msg)
        self.eco("\n>>> " + msg)

    # ------------------------------------------------------------------ solo
    def _solo(self, c):
        """Material da camada. Mohr-Coulomb drenado já rodou em sapata/. Os outros modelos usam os números do SoilModel
        e os atributos confirmados no PLAXIS real pelo soiltest/ (criação do material e ensaios); ainda não rodaram
        neste modelo de estacas. OCR no material: nome confirmado, efeito aqui [não testado]."""
        g, log = self.g_i, self.log
        mod = c.get("modelo") or "MC"
        info = MODELOS_SOLO[mod]
        mat = g.soilmat()
        ident, n = c["nome"], 2
        while ident in self.nomes_solo:             # duas camadas com o mesmo nome
            ident, n = f"{c['nome']}_{n}", n + 1
        self.nomes_solo.add(ident)
        definir(log, mat, "Identification", ident, ("MaterialName",))
        ops = [lambda: mat.setproperties("SoilModel", info["numero"]), lambda: mat.setproperties("SoilModel", info["nome"])]
        tentar(log, f"{c['nome']}: SoilModel {info['nome']}", *ops)
        dren = c.get("drenagem") or "D"
        tentar(log, f"{c['nome']}: DrainageType {DRENAGENS[dren]}",
               lambda: mat.setproperties("DrainageType", DRENAGENS[dren]),
               lambda: mat.setproperties("DrainageType", {"D": 0, "UA": 1}[dren]))
        definir(log, mat, "gammaUnsat", c["gamma_unsat"], ("gamma_unsat",))
        definir(log, mat, "gammaSat", c["gamma_sat"], ("gamma_sat",))
        aplicados = []
        for k in info["campos"]:
            nomes = ATRIBUTOS[k]
            v = max(c[k], 0.1) if k == "c" else c[k]
            if k == "OCR" and v == 1:
                continue                      # padrão do PLAXIS
            definir(log, mat, nomes[0], v, nomes[1:])
            aplicados.append((nomes, v))
        self._reler(c["nome"], mat, aplicados)
        return mat

    def _reler(self, camada, mat, aplicados):
        """Lê de volta os parâmetros: em alguns modelos, mudar um pode mexer em outro. Reaplica uma vez e avisa."""
        def lido(nomes):
            for n in nomes:
                try:
                    return float(valor(getattr(mat, n)))
                except Exception:  # noqa: BLE001
                    continue
            return None

        def errados():
            return [(n, v, x) for n, v in aplicados for x in [lido(n)] if x is not None and abs(x - v) > 1e-3 * max(abs(v), 1e-9)]
        ruins = errados()
        for n, v, _ in ruins:
            opcional(self.log, f"{camada}: reaplicar {n[0]}", lambda n=n, v=v: definir(self.log, mat, n[0], v, n[1:]))
        for n, v, x in (errados() if ruins else []):
            self.avisos.append(f"camada {camada}: pedi {n[0]} = {v:g} e o PLAXIS ficou com {x:g}; confira o material no Input.")

    # ------------------------------------------------------------------ materiais estruturais
    def _mat_estaca(self, m):
        """[tutorial] _embeddedbeammat "Identification" ... "MaterialType" "Elastic" "Gamma" 6 "CrossSectionType"
        "Predefined" "PredefinedCrossSectionType" "Solid circular beam" "Diameter" 1.5 "E" 30000000
        "AxialSkinResistance" "Linear" "TSkinStartMax" 200 "TSkinEndMax" 500 "FMax" 10000"""
        g, log = self.g_i, self.log
        pares = ("Identification", m["nome"], "MaterialType", "Elastic", "Gamma", m["gamma"],
                 "CrossSectionType", "Predefined", "PredefinedCrossSectionType", "Solid circular beam",
                 "Diameter", m["D"], "E", m["E"], "AxialSkinResistance", "Linear",
                 "TSkinStartMax", m["TSkinStartMax"], "TSkinEndMax", m["TSkinEndMax"], "FMax", m["FMax"])
        bm = opcional(log, f"embeddedbeammat {m['nome']} (um comando, como no tutorial)",
                      lambda: g.embeddedbeammat(*pares))
        if bm is not None:
            return lista(bm)[0]
        bm = lista(tentar(log, "embeddedbeammat vazio", lambda: g.embeddedbeammat()))[0]
        definir(log, bm, "Identification", m["nome"])
        definir(log, bm, "MaterialType", "Elastic")
        definir(log, bm, "Gamma", m["gamma"], ("gamma", "w"))
        definir(log, bm, "CrossSectionType", "Predefined", ("BeamType",))
        definir(log, bm, "PredefinedCrossSectionType", "Solid circular beam",
                ("PredefinedBeamType", "Massive circular beam"))
        definir(log, bm, "Diameter", m["D"])
        definir(log, bm, "E", m["E"], ("Eref", "E1"))
        definir(log, bm, "AxialSkinResistance", "Linear")
        definir(log, bm, "TSkinStartMax", m["TSkinStartMax"], ("TskinStartMax",))
        definir(log, bm, "TSkinEndMax", m["TSkinEndMax"], ("TskinEndMax",))
        definir(log, bm, "FMax", m["FMax"], ("Fmax",))
        return bm

    def _mat_bloco(self, caso, der):
        """[validado] mesma receita da placa da sapata (platemat elástica isotrópica)."""
        g, log, b = self.g_i, self.log, caso["blocos"]
        pm = g.platemat()
        definir(log, pm, "Identification", "Bloco", ("MaterialName",))
        definir(log, pm, "MaterialType", "Elastic", ("PlateType",))
        definir(log, pm, "Isotropic", True, ("isotropic",))
        definir(log, pm, "gamma", b["gamma"], ("Gamma",))
        definir(log, pm, "d", b["espessura"], ("D", "Thickness"))
        definir(log, pm, "E1", der["E_bloco"], ("E", "Eref"))
        definir(log, pm, "StructNu12", b["nu"], ("nu12", "nu", "Nu12"))
        return pm

    # ------------------------------------------------------------------ modelo
    def construir(self, caso, der):
        g, log = self.g_i, self.log
        d = der["dominio"]
        self.etapa("Novo projeto [validado]")
        self.s_i.new()
        g.setproperties("Title", caso.get("titulo") or caso["id"], "UnitForce", "kN", "UnitLength", "m",
                        "UnitTime", "day", "WaterWeight", 10.0)
        if caso.get("empresa"):
            opcional(log, "Company", lambda: g.setproperties("Company", caso["empresa"]))
        g.SoilContour.initializerectangular(d["xmin"], d["ymin"], d["xmax"], d["ymax"])

        self.etapa(f"Borehole e {len(der['camadas'])} camada(s); NA em z = {caso['nivel_agua']} "
                   f"[1 camada validado; várias: não testado]")
        bh = g.borehole(d["xmin"], d["ymin"])
        bh.Head = caso["nivel_agua"]
        for c in der["camadas"]:
            esp = c.get("espessura_modelo", c["espessura"])
            g.soillayer(esp)
        mats = [self._solo(c) for c in der["camadas"]]
        for i, m in enumerate(mats):
            tentar(log, f"material da camada {i + 1}",
                   lambda i=i, m=m: setattr(g.Soillayers[i].Soil, "Material", m),
                   lambda i=i, m=m: g.setmaterial(g.Soillayers[i], m))

        self.etapa(f"Modo Structures: {len(der['materiais'])} material(is) de estaca [tutorial]")
        g.gotostructures()
        mats_est = {}
        for m in der["materiais"]:
            mats_est[m["nome"]] = self._mat_estaca(m)
            self.nomes["materiais"][m["nome"]] = nome_de(mats_est[m["nome"]])

        self.etapa(f"{len(der['estacas'])} embedded beam(s), do topo para a ponta [tutorial]")
        for e in der["estacas"]:
            res = tentar(log, f"embeddedbeam {e['nome']}",
                         lambda e=e: g.embeddedbeam((e["x"], e["y"], e["z_topo"]), (e["x"], e["y"], e["z_ponta"])),
                         lambda e=e: g.embeddedbeam(e["x"], e["y"], e["z_topo"], e["x"], e["y"], e["z_ponta"]))
            linha = opcional(log, "linha do embedded beam", lambda res=res: achar(res, "Line"))
            eb = None
            if linha is not None:
                eb = opcional(log, "Line.EmbeddedBeam", lambda: linha.EmbeddedBeam)
            if eb is None:
                eb = achar(res, "Embedded")
            mat = mats_est[e["material"]]
            tentar(log, f"material {e['nome']} -> {e['material']}",
                   lambda eb=eb, mat=mat: g.setmaterial(eb, mat),                     # [tutorial]
                   lambda eb=eb, mat=mat: eb.setproperties("Material", mat),
                   lambda eb=eb, mat=mat: setattr(eb, "Material", mat))
            self.nomes["estacas"][e["nome"]] = {"linha": nome_de(linha) if linha is not None else None,
                                                "embedded_beam": nome_de(eb), "x": e["x"], "y": e["y"],
                                                "z_topo": e["z_topo"], "z_ponta": e["z_ponta"]}

        self.placas = []
        if der["blocos"]:
            self.etapa(f"{len(der['blocos'])} bloco(s) como placa em z = topo das estacas [validado na sapata]")
            pm = self._mat_bloco(caso, der)
            for b in der["blocos"]:
                z = b["z"]
                poly = lista(g.surface((b["x0"], b["y1"], z), (b["x1"], b["y1"], z),
                                       (b["x1"], b["y0"], z), (b["x0"], b["y0"], z)))[0]
                placa = lista(g.plate(poly))[0]
                placa.Material = pm
                self.placas.append(placa)
                self.nomes["blocos"][b["grupo"]] = {"superficie": nome_de(poly), "placa": nome_de(placa)}
                b["_poly"] = poly

        self.etapa(f"{len(der['cargas'])} carga(s)")
        self.cargas = []
        blocos_por_grupo = {b["grupo"]: b for b in der["blocos"]}
        for c in der["cargas"]:
            if c["tipo"] == "bloco_distribuida":
                poly = blocos_por_grupo[c["alvo"]]["_poly"]
                carga = lista(tentar(log, f"surfload bloco {c['alvo']} [validado na sapata]",
                                     lambda poly=poly: g.surfload(poly)))[0]
                definir(log, carga, "sigz", -c["q"])
            else:
                rot = "[tutorial]" if c["tipo"] == "estaca_pontual" else "[não testado]"
                carga = lista(tentar(log, f"pointload em {c['alvo']} {rot}",
                                     lambda c=c: g.pointload((c["x"], c["y"], c["z"])),
                                     lambda c=c: g.pointload(c["x"], c["y"], c["z"])))
                carga = achar(carga, "Load") if len(carga) > 1 else carga[0]
                definir(log, carga, "Fz", -c["F"])
            self.cargas.append(carga)
            self.nomes["cargas"].append({"alvo": c["alvo"], "tipo": c["tipo"], "objeto": nome_de(carga), "F": c["F"],
                                         "x": c["x"], "y": c["y"], "z": c["z"]})

        self.etapa(f"Malha: fator {der['fator_malha']} [validado]")
        g.gotomesh()
        tentar(log, "mesh", lambda: g.mesh(der["fator_malha"]),
               lambda: g.mesh("Coarseness", der["fator_malha"]))                     # [tutorial]

        pontos = [(c["x"], c["y"], c["z"], c["alvo"]) for c in der["cargas"]][:20]
        if self.senha is not None and pontos:
            self.etapa(f"{len(pontos)} ponto(s) de curva no topo das estacas / centro dos blocos [validado]")

            def _curva():
                from plxscripting.easy import new_server
                porta = g.selectmeshpoints()
                s_o, g_o = new_server(self.host, porta, password=self.senha)
                for x, y, z, _ in pontos:
                    g_o.addcurvepoint("node", x, y, z)
                g_o.update()
                return True
            if opcional(log, "pontos de curva", _curva):
                self.nomes["curva"] = [{"alvo": a, "x": x, "y": y, "z": z} for x, y, z, a in pontos]

        self.etapa("Fases: Initial (K0) -> Estacas -> Carga")
        g.gotostages()
        tentar(log, "Initial = K0 procedure",
               lambda: setattr(g.InitialPhase, "DeformCalcType", "K0 procedure"),
               lambda: g.InitialPhase.setproperties("DeformCalcType", "K0 procedure"))
        f1 = g.phase(g.InitialPhase)
        f1.Identification = "Estacas"
        tentar(log, "activate EmbeddedBeams [tutorial]",
               lambda: g.activate(g.EmbeddedBeams, f1),
               lambda: [g.activate(eb, f1) for eb in g.EmbeddedBeams])
        for p_ in self.placas:
            ativar(log, g, p_, f1, "bloco")
        f2 = g.phase(f1)
        f2.Identification = "Carga"
        f2.Deform.ResetDisplacementsToZero = True
        for c in self.cargas:
            ativar(log, g, c, f2, "carga")
        n = int(caso["carga"]["passos"])
        opcional(log, "passos mínimos", lambda: f2.Deform.setproperties("UseDefaultIterationParams", False),
                 )
        opcional(log, f"MaxLoadFractionPerStep = 1/{n} [validado]",
                 lambda: f2.Deform.setproperties("MaxLoadFractionPerStep", 1.0 / n))
        opcional(log, "MaxStepsStored", lambda: f2.setproperties("MaxStepsStored", max(2 * n, 100)))
        self.fases = [("Estacas", f1), ("Carga", f2)]
        self.nomes["fases"] = [i for i, _ in self.fases]
        return self.fases

    def calcular(self):
        t0 = time.time()
        self.etapa("Calculando [validado]")
        erro = None
        try:
            tentar(self.log, "calculate", lambda: self.g_i.calculate())
        except ErroPlaxis as e:                 # como em sapata/: a fase que rompe pode fazer calculate() levantar erro
            erro = e
            self.log.append(f"[calculate levantou erro] {e}"[:600])
        res = []
        for ident, f in self.fases:
            r = {"fase": ident}
            r["LogInfo"] = opcional(self.log, f"LogInfo {ident}", lambda f=f: str(valor(f.LogInfo)))
            if r["LogInfo"] is None:
                self.avisos.append(f"não consegui ler se a fase {ident} terminou bem; confira no PLAXIS.")
            r["ok"] = r["LogInfo"] is None or str(r["LogInfo"]).strip() == "0"
            res.append(r)
        if erro is not None:
            # só é parada do cálculo se alguma fase registrou LogInfo diferente de 0; senão nada foi calculado
            if all(r["LogInfo"] is None or r["ok"] for r in res):
                raise erro
            self.avisos.append(f"o PLAXIS parou o cálculo antes do fim: {erro}"[:400])
        return res, round(time.time() - t0, 1)


def rodar(s_i, g_i, caso, der, pasta, senha=None, calcular=True, eco=print):
    """Monta (e calcula) um caso e grava modelo_info.json e ultimo_modelo_estacas.json na pasta de resultados."""
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p3d"))
    m = EstacasPlaxis3D(s_i, g_i, senha=senha, eco=eco)
    info = {"id": caso["id"], "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": False}
    try:
        m.construir(caso, der)
        tentar(m.log, "salvar [validado]", lambda: g_i.save(proj), lambda: s_i.save(proj))
        if calcular:
            info["fases_calc"], info["t_calc_s"] = m.calcular()
            tentar(m.log, "salvar com resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
            ruins = [r for r in info["fases_calc"] if not r["ok"]]
            info["ok"] = not ruins
            if ruins:
                info["erro"] = f"fase {ruins[0]['fase']} sem sucesso (LogInfo {ruins[0]['LogInfo']})"
        else:
            info["ok"] = True
            info["calculado"] = False
    except Exception as e:  # noqa: BLE001
        info["erro"] = f"{type(e).__name__}: {e}"[:3000]
    info["nomes"] = m.nomes
    info["avisos"] = m.avisos
    info["cargas"] = [{k: v for k, v in c.items() if not k.startswith("_")} for c in der["cargas"]]
    info["estacas"] = [{k: e[k] for k in ("nome", "x", "y", "z_topo", "z_ponta", "D", "comprimento", "material", "Rl",
                                         "Rp", "R_total")} for e in der["estacas"]]
    info["log_api"] = m.log
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    with open(os.path.join(pasta, "ultimo_modelo_estacas.json"), "w", encoding="utf-8") as fh:
        json.dump({k: info[k] for k in ("id", "projeto", "nomes", "cargas", "estacas")}, fh, ensure_ascii=False,
                  indent=1, default=str)
    return info
