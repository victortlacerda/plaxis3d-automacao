# -*- coding: utf-8 -*-
"""Radier estaqueado: quais estacas ficam sob cada radier, conferências e divisão da carga entre estacas e solo.

Só contas de geometria e de equilíbrio; não fala com o PLAXIS nem define o radier (isso é do modelador de radier).
Aqui um radier é apenas: nome, contorno [(x, y), ...] em coordenadas locais e z do plano da placa.

Ligação estaca-radier (PLAXIS 3D 2025.1, Reference Manual, "Embedded beams"): se a estaca e a estrutura estão ativas e
têm o mesmo ponto, o nó do topo fica ligado de forma rígida à estrutura; com a estrutura inativa, fica ligado
(rotulado) ao solo. Havendo interface sob a placa, a estaca se liga à placa, e não à interface (corrigido no 2011.01).
Por isso o topo de cada estaca precisa estar exatamente no plano da placa.

Divisão da carga: coeficiente do radier estaqueado (ISSMGE TC 212, Combined Pile-Raft Foundation Guideline, 2013)
    alfa = soma das forças no topo das estacas / carga vertical total
  alfa = 1: só as estacas carregam (grupo com bloco sem contato); alfa = 0: radier sem estacas.
"""
from __future__ import annotations

import math

from estacas3d.entrada import ErroEntrada, br

LIGACOES = {"rigida": "Rigid", "rotulada": "Hinged", "livre": "Free"}
AJUSTE_MAX = 1.0        # m; diferença de cota entre topo da estaca e radier que o programa corrige sozinho


def area_contorno(P):
    return abs(sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P)))) / 2.0


def distancia_borda(x, y, P):
    """Distância do ponto à borda do contorno: positiva dentro, negativa fora."""
    d, dentro = float("inf"), False
    for i in range(len(P)):
        (x1, y1), (x2, y2) = P[i - 1], P[i]
        dx, dy = x2 - x1, y2 - y1
        c2 = dx * dx + dy * dy
        t = 0.0 if c2 == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / c2))
        d = min(d, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * dx / dy:
            dentro = not dentro
    return d if dentro else -d


def associar(radiers, estacas):
    """Põe cada estaca no radier que contém o seu centro e leva o topo ao plano da placa, mantendo a ponta.
    radiers: [{"nome", "contorno", "z"}]. Devolve (estacas novas com o campo "radier", {radier: [nomes]}, avisos)."""
    novas, por, avisos = [], {r["nome"]: [] for r in radiers}, []
    for e in estacas:
        e = dict(e, radier="")
        for r in radiers:
            db = distancia_borda(e["x"], e["y"], r["contorno"])
            if db < -1e-6:
                if db > -e["D"] / 2:
                    avisos.append(f"{e['nome']}: parte da estaca cai sob o radier {r['nome']}, mas o centro está fora; "
                                  "ela fica solta do radier.")
                continue
            if e["radier"]:
                raise ErroEntrada(f"{e['nome']}: está sob dois radiers ({e['radier']} e {r['nome']})")
            e["radier"] = r["nome"]
            por[r["nome"]].append(e["nome"])
            if db < e["D"] / 2 - 1e-6:
                avisos.append(f"{e['nome']}: a estaca passa da borda do radier {r['nome']}.")
            dz = r["z"] - e["z_topo"]
            if abs(dz) > 1e-6:
                if abs(dz) > AJUSTE_MAX or e["comprimento"] + dz <= 0:
                    raise ErroEntrada(f"{e['nome']}: topo em z = {br(e['z_topo'])} m e radier {r['nome']} em z = "
                                      f"{br(r['z'])} m; iguale as cotas.")
                avisos.append(f"{e['nome']}: topo levado de z = {br(e['z_topo'])} para {br(r['z'])} m (plano do radier), "
                              f"com a ponta na mesma cota; comprimento {br(e['comprimento'] + dz)} m.")
                e["comprimento"] = round(e["comprimento"] + dz, 6)
                e["z_topo"] = r["z"]
        novas.append(e)
    return novas, por, avisos


def divisao(carga, peso_radier, N_topo):
    """Divisão da carga vertical num instante. Forças em kN, compressão positiva.
    carga = externa aplicada sobre o radier até ali; N_topo = {estaca: N no topo}, das estacas do radier."""
    total = carga + peso_radier
    est = sum(N_topo.values())
    return {"carga_kN": carga, "peso_radier_kN": peso_radier, "total_kN": total, "estacas_kN": est,
            "contato_kN": total - est, "alfa": est / total if total > 1e-9 else None}


def conferir_divisao(d):
    """Avisos sobre um resultado de divisao() que não fecha com o equilíbrio."""
    a = d["alfa"]
    if a is None:
        return []
    if a > 1.02:
        return [f"as estacas somam {br(100 * a, 0)} % da carga: mais do que o total aplicado. Pode ser atrito negativo "
                "sob o radier ou leitura errada da força no topo; confira no Output."]
    if a < 0:
        return ["a soma das forças no topo das estacas deu tração; confira a leitura no Output."]
    return []
