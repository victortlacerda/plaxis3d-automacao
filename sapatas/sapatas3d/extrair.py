# -*- coding: utf-8 -*-
"""Lê o Output depois do cálculo e grava CSV e gráfico.

  - curva carga × recalque no centro de cada sapata (leitura já validada em sapata/ com um ponto só);
  - recalque, giro e momentos das placas na carga de serviço [não testado]: getresults de Plate (X, Y, Z, Uz, M11, M22)
    nos dois passos em volta de ΣMstage = 1/fator, com interpolação;
  - cargas em que o recalque chega a 25 mm e a 10 % de B, e distorção entre sapatas.
O recalque do centro lido nas placas confere o ponto de curva de cada sapata: se não baterem, sai um aviso.
"""
from __future__ import annotations

import csv
import json
import math
import os

from estacas3d.api import opcional, tentar
from estacas3d.extrair import Extrator, _n, _vals, mstage

from .entrada import br, dentro


def interpolar(pares, alvo):
    """y em x = alvo numa lista [(x, y)]; None se o alvo não foi atingido. Vale o primeiro cruzamento."""
    for (x0, y0), (x1, y1) in zip(pares, pares[1:]):
        if min(x0, x1) - 1e-9 <= alvo <= max(x0, x1) + 1e-9 and x1 != x0:
            return y0 + (y1 - y0) * (alvo - x0) / (x1 - x0)
    return None


class ExtratorSapatas(Extrator):
    avisos = ()

    def _placas(self, passo):
        """{sapata: [(x, y, recalque_mm, M11, M22)]} num passo."""
        g_o, rt = self.g_o, self.g_o.ResultTypes.Plate

        def ler(*nomes):
            return _vals(tentar(self.log, f"Plate {nomes[0]}",
                                *[lambda n=n: g_o.getresults(passo, getattr(rt, n), "node") for n in nomes]))
        X, Y, Z, U = ler("X"), ler("Y"), ler("Z"), ler("Uz")
        M = [opcional(self.log, f"momento {k}", lambda k=k: ler(k, k + "_3D")) or [None] * len(X) for k in ("M11", "M22")]
        if len({len(v) for v in (X, Y, Z, U, *M)}) != 1:
            raise RuntimeError("as listas de resultados das placas vieram com tamanhos diferentes")
        por = {s["nome"]: [] for s in self.info["sapatas"]}
        for x, y, z, u, m1, m2 in zip(X, Y, Z, U, *M):
            for s in self.info["sapatas"]:
                if abs(z - s["cz"]) < 0.02 and dentro(s, x, y):
                    por[s["nome"]].append((x, y, -u * 1000.0, m1, m2))
                    break
        return por

    @staticmethod
    def _medidas(s, nos):
        """Centro, giro e momentos de uma sapata num passo. O giro vem do plano ajustado aos recalques dos nós."""
        if not nos:
            return {}
        cx, cy = s["x"], s["y"]
        centro = min(nos, key=lambda n: math.hypot(n[0] - cx, n[1] - cy))
        k = len(nos)
        mx, my, mu = (sum(n[i] for n in nos) / k for i in range(3))
        sxx = sum((n[0] - mx) ** 2 for n in nos)
        syy = sum((n[1] - my) ** 2 for n in nos)
        sxy = sum((n[0] - mx) * (n[1] - my) for n in nos)
        sxu = sum((n[0] - mx) * (n[2] - mu) for n in nos)
        syu = sum((n[1] - my) * (n[2] - mu) for n in nos)
        det = sxx * syy - sxy ** 2
        out = {"centro_mm": centro[2]}
        if det > 1e-9:
            # mm por m = 1/1000: o giro sai em mm/m
            out["gx"], out["gy"] = (sxu * syy - syu * sxy) / det, (syu * sxx - sxu * sxy) / det
        for i, nome in ((3, "M11"), (4, "M22")):
            vs = [n[i] for n in nos if n[i] is not None]
            if vs:
                out[nome] = max(vs, key=abs)
        return out

    def servico(self):
        """Medidas das placas em ΣMstage = 1/fator, e o recalque do centro no último passo (conferência da curva)."""
        passos = [(mstage(p), p) for p in list(self.fase.Steps.value)]
        ult = self._placas(passos[-1][1])
        fim = {s["nome"]: self._medidas(s, ult[s["nome"]]).get("centro_mm") for s in self.info["sapatas"]}
        alvo, depois = 1.0 / self.info["fator"], None
        antes = (0.0, None)
        for ms, p in passos:
            if ms >= alvo - 1e-6:
                depois = (ms, p)
                break
            antes = (ms, p)
        if depois is None:
            return {}, fim
        b = self._placas(depois[1])
        a = self._placas(antes[1]) if antes[1] is not None and depois[0] - alvo > 1e-6 else None
        out = {}
        for s in self.info["sapatas"]:
            mb = self._medidas(s, b[s["nome"]])
            if depois[0] - alvo > 1e-6:
                t = (alvo - antes[0]) / (depois[0] - antes[0])
                ma = self._medidas(s, a[s["nome"]]) if a else {k: 0.0 for k in mb}
                mb = {k: ma[k] + t * (v - ma[k]) for k, v in mb.items() if k in ma}
            out[s["nome"]] = mb
        return out, fim

    def extrair(self, pasta):
        self.avisos = []
        self.abrir_output()
        self.eco("    lendo as curvas")
        curva = opcional(self.log, "curva", self.curva) or []
        self.eco("    lendo as placas")
        serv, fim = opcional(self.log, "placas", self.servico) or ({}, {})
        if not curva:
            self.avisos.append("a curva carga × recalque não veio do Output; veja extracao_log.json.")
        if not any(fim.values()):
            self.avisos.append("os resultados das placas não vieram do Output (giro, momentos e conferência das curvas); veja extracao_log.json.")
        elif serv and not any("M11" in v for v in serv.values()):
            self.avisos.append("os momentos nas placas não vieram do Output; veja extracao_log.json.")
        faltam = [k for k, v in fim.items() if v is None]
        if faltam and any(fim.values()):
            self.avisos.append(f"sem resultado de placa em {', '.join(faltam[:8])}: giro e momentos ficam em branco.")
        ultimo = {r["ponto"]: r["recalque_mm"] for r in curva}
        ruins = [k for k, u in ultimo.items() if fim.get(k) is not None and abs(u - fim[k]) > max(0.5, 0.05 * abs(fim[k]))]
        if ruins:
            self.avisos.append(f"o recalque da curva não bate com o da placa em {', '.join(ruins[:8])}: a curva pode estar "
                               "ligada à sapata errada. Confira no Output antes de usar.")
        ms = max([r["SumMstage"] for r in curva], default=None)
        res = resumo(self.info, curva, serv)
        par = distorcao(self.info["sapatas"], {r["sapata"]: r["recalque_mm"] for r in res})
        self.dados = {"curva": curva, "resumo": res, "distorcao": par, "fator": self.info["fator"],
                      "fator_atingido": None if ms is None else ms * self.info["fator"]}
        os.makedirs(pasta, exist_ok=True)
        arqs = gravar(pasta, curva, res)
        with open(os.path.join(pasta, "extracao_log.json"), "w", encoding="utf-8") as fh:
            json.dump(self.log, fh, ensure_ascii=False, indent=1)
        return arqs


def resumo(info, curva, serv):
    out = []
    for s in info["sapatas"]:
        pts = [(0.0, 0.0)] + [(r["carga_kN"], r["recalque_mm"]) for r in curva if r["ponto"] == s["nome"]]
        inv, v = [(u, f) for f, u in pts], serv.get(s["nome"]) or {}
        carregada = s["F"] > 0
        rec = interpolar(pts, s["carga_kN"]) if carregada and len(pts) > 1 else None
        if rec is None:
            rec = v.get("centro_mm")
        out.append({"sapata": s["nome"], "carga_kN": s["carga_kN"], "tensao_kPa": s["q_servico"], "recalque_mm": rec,
                    "giro_mm_m": math.hypot(v["gx"], v["gy"]) if "gx" in v else None,
                    "M11_kNm_m": v.get("M11"), "M22_kNm_m": v.get("M22"),
                    "F_25mm_kN": interpolar(inv, 25.0) if carregada else None,
                    "F_10pctB_kN": interpolar(inv, 100.0 * s["B"]) if carregada else None})
    return out


def distorcao(sapatas, rec):
    """Par de sapatas com a maior distorção: diferença de recalque / distância entre centros."""
    pior = None
    for i, a in enumerate(sapatas):
        for b in sapatas[i + 1:]:
            if rec.get(a["nome"]) is None or rec.get(b["nome"]) is None:
                continue
            dist = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
            if dist < 1e-6:
                continue
            dif = abs(rec[a["nome"]] - rec[b["nome"]])
            if pior is None or dif / dist > pior["mm_por_m"]:
                pior = {"a": a["nome"], "b": b["nome"], "diferenca_mm": dif, "distancia_m": dist, "mm_por_m": dif / dist,
                        "um_para": dist * 1000 / dif if dif > 1e-6 else None}
    return pior


def gravar(pasta, curva, res):
    arqs = {}

    def tabela(nome, cab, linhas):
        arqs[nome] = os.path.join(pasta, nome)
        with open(arqs[nome], "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(cab)
            w.writerows(linhas)
    if curva:
        tabela("sapatas_curva.csv", ["sapata", "passo", "SumMstage", "carga_kN", "recalque_mm"],
               [[r["ponto"], r["passo"], _n(r["SumMstage"]), _n(r["carga_kN"], 1), _n(r["recalque_mm"], 3)] for r in curva])
        arqs.update(grafico(pasta, curva))
    cols = [k for k in res[0] if k != "sapata"]
    tabela("sapatas_resumo.csv", ["sapata"] + cols, [[r["sapata"]] + [_n(r[c], 2) for c in cols] for r in res])
    return arqs


def grafico(pasta, curva):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return {}
    fig, ax = plt.subplots(figsize=(7, 5))
    nomes = list(dict.fromkeys(r["ponto"] for r in curva))
    for n in nomes[:8]:
        rs = [r for r in curva if r["ponto"] == n]
        ax.plot([0.0] + [r["carga_kN"] for r in rs], [0.0] + [r["recalque_mm"] for r in rs], marker="o", ms=3, label=n)
    ax.invert_yaxis()
    ax.set_xlabel("Carga na sapata (kN)")
    ax.set_ylabel("Recalque do centro (mm)")
    ax.set_title("Carga × recalque (PLAXIS 3D)" + (f": 8 de {br(len(nomes))} sapatas" if len(nomes) > 8 else ""))
    ax.grid(alpha=.3)
    ax.legend(fontsize=8)
    p = os.path.join(pasta, "sapatas_curva.png")
    fig.tight_layout()
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return {"sapatas_curva.png": p}
