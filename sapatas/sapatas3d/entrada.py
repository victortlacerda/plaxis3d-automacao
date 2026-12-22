# -*- coding: utf-8 -*-
"""Caso de sapatas: leitura do contrato v1 do app de locação, conferências e valores calculados.

Convenções do CONTRATO.md: m, kN; z = 0 no terreno, negativo para baixo; (x, y) = centro da sapata em coordenadas
locais; cz = z do plano da sapata (a base); L em x e W em y antes da rotação; cantos já rotacionados.
"""
from __future__ import annotations

import copy
import json
import math

from estacas3d import contrato_locacao as CL
from estacas3d import entrada as EE

ErroEntrada, br, salvar = EE.ErroEntrada, EE.br, EE.salvar

# campo opcional "modelo_sapatas" do contrato
MODELO = {
    "fck_MPa": 25.0,          # Ecs da NBR 6118
    "gamma_concreto": 25.0,   # kN/m3
    "nu": 0.2,
    "fator_carga": 3.0,       # a fase Carga vai até fator x carga de serviço
    "passos": 30,             # mínimo de passos na fase Carga
    "malha": "medium",
    "refino": 0.25,           # CoarsenessFactor da superfície das sapatas (1 = sem refino)
}


def de_locacao(dados):
    """Contrato v1 (dicionário) -> (caso, avisos). Sem solo no contrato levanta ErroEntrada: não há solo de exemplo."""
    loc = CL.ler_dict(dados)
    if not loc.sapatas:
        raise ErroEntrada("não há sapatas na locação")
    if not loc.solo:
        raise ErroEntrada("falta o solo: preencha as camadas na aba Solo")
    avisos = list(loc.avisos)
    if loc.estacas:
        avisos.append(f"{len(loc.estacas)} estaca(s) da locação não entram: este programa só modela sapatas.")
    modelo = dict(MODELO)
    modelo.update({k: v for k, v in (dados.get("modelo_sapatas") or {}).items() if k in MODELO and v is not None})
    d = loc.dominio_sugerido
    return {
        "tipo": "sapatas", "id": EE._slug(loc.nome or "caso") + "_sapatas", "titulo": f"{loc.nome or 'Sapatas'}: sapatas",
        "nivel_agua": loc.solo["nivel_agua"], "camadas": copy.deepcopy(loc.solo["camadas"]),
        "sapatas": [{"nome": s.nome, "x": s.x, "y": s.y, "cz": s.cz, "L": s.L, "W": s.W, "d": s.d, "B": s.B,
                     "rot_graus": s.rot_graus, "cantos": [list(c) for c in s.cantos], "carga_kN": s.carga_kN,
                     "grupo": s.grupo, "x_global": s.x_global, "y_global": s.y_global} for s in loc.sapatas],
        "modelo": modelo, "origem_global": list(loc.origem_global),
        "dominio": {k: getattr(d, k) for k in ("xmin", "xmax", "ymin", "ymax", "profundidade")} if d else None,
    }, avisos


def ler(caminho):
    """JSON do app de locação ou caso.json salvo por uma rodada. Devolve (caso, avisos)."""
    with open(caminho, encoding="utf-8-sig") as fh:
        dados = json.load(fh)
    if dados.get("tipo") == "sapatas" and "camadas" in dados:
        return dados, []
    return de_locacao(dados)


# ---------------------------------------------------------------------- geometria
def sobrepostas(a, b, tol=1e-3):
    """True se os dois quadriláteros convexos se sobrepõem em planta (eixos separadores); encostar não conta."""
    for P in (a, b):
        for i in range(4):
            (x1, y1), (x2, y2) = P[i], P[(i + 1) % 4]
            n = math.hypot(x2 - x1, y2 - y1)
            nx, ny = (y2 - y1) / n, (x1 - x2) / n
            pa, pb = [x * nx + y * ny for x, y in a], [x * nx + y * ny for x, y in b]
            if max(pa) <= min(pb) + tol or max(pb) <= min(pa) + tol:
                return False
    return True


def dentro(s, x, y, tol=0.01):
    """True se (x, y) está na sapata s."""
    a = math.radians(s["rot_graus"])
    dx, dy = x - s["x"], y - s["y"]
    return (abs(dx * math.cos(a) + dy * math.sin(a)) <= s["L"] / 2 + tol
            and abs(-dx * math.sin(a) + dy * math.cos(a)) <= s["W"] / 2 + tol)


def dominio(caso):
    """O do app (sugerido ou digitado lá); sem ele, folga = máx(3 x maior lado, 5 m) e fundo = 4 x maior lado abaixo
    da sapata mais funda, a mesma regra de tela_sapatas.js."""
    if caso.get("dominio"):
        return dict(caso["dominio"])
    lado = max(max(s["L"], s["W"]) for s in caso["sapatas"])
    folga = max(3 * lado, 5.0)
    xs, ys = zip(*[c for s in caso["sapatas"] for c in s["cantos"]])
    return {"xmin": min(xs) - folga, "xmax": max(xs) + folga, "ymin": min(ys) - folga, "ymax": max(ys) + folga,
            "profundidade": math.ceil(max(max(-s["cz"] for s in caso["sapatas"]) + 4 * lado, 5.0))}


# ---------------------------------------------------------------------- conferências e derivados
def conferir(caso, dom):
    P, m, sap = [], caso["modelo"], caso["sapatas"]
    for c in caso["camadas"]:
        P += [f"camada {c['nome']}: {x}" for x in CL.problemas_camada(c, exige_estaca=False)]
    for k, v in m.items():
        if k != "malha" and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)):
            P.append(f"{k} não é número")
    if P:
        raise ErroEntrada("; ".join(P))
    if m["malha"] not in EE.PRESETS_MALHA:
        P.append(f"malha desconhecida: {m['malha']}")
    if not 10 <= m["fck_MPa"] <= 50:
        P.append("fck precisa ficar entre 10 e 50 MPa")
    if m["fator_carga"] < 1:
        P.append("o fator nas cargas precisa ser >= 1")
    if m["passos"] < 1 or not 0 < m["refino"] <= 1 or not 0 <= m["nu"] < 0.5 or m["gamma_concreto"] <= 0:
        P.append("passos >= 1, refino entre 0 e 1, Poisson do concreto entre 0 e 0,5 e peso do concreto > 0")
    nomes = [s["nome"] for s in sap]
    for n in sorted({n for n in nomes if nomes.count(n) > 1}):
        P.append(f"nome de sapata repetido: {n}")
    for s in sap:
        if s["cz"] > 0:
            P.append(f"{s['nome']}: plano acima do terreno (z > 0)")
        if s["cz"] <= -dom["profundidade"]:
            P.append(f"{s['nome']}: abaixo do fundo do modelo")
        if s["carga_kN"] < 0:
            P.append(f"{s['nome']}: carga negativa (só compressão, positiva para baixo)")
        if any(not (dom["xmin"] < x < dom["xmax"] and dom["ymin"] < y < dom["ymax"]) for x, y in s["cantos"]):
            P.append(f"{s['nome']}: fora do domínio")
    if not any(s["carga_kN"] > 0 for s in sap):
        P.append("nenhuma sapata tem carga; preencha a coluna Carga na tabela")
    for i, a in enumerate(sap):
        for b in sap[i + 1:]:
            if abs(a["cz"] - b["cz"]) < 0.05 and sobrepostas(a["cantos"], b["cantos"]):
                P.append(f"{a['nome']} e {b['nome']} se sobrepõem")
    if P:
        raise ErroEntrada("; ".join(P))


def peso_liquido(s, cams, na, gamma_concreto):
    """γ da placa. O volume da sapata enterrada continua ocupado pelo solo no modelo, então o peso desse solo é
    descontado (Bentley, "Considerations for modelling a thick slab as a plate")."""
    t = min(s["d"], -s["cz"])
    if t <= 0:
        return gamma_concreto
    return max(gamma_concreto - EE.gamma_medio_solo(cams, s["cz"] + t, s["cz"], na) * t / s["d"], 0.0)


def avisos(caso, dom):
    A = EE.avisos(dict(caso, estacas=[]), dom, [], [])
    chave = ("nome", "espessura", "E", "c", "phi")
    exemplo = [tuple(c[k] for k in chave) for c in EE.PADRAO["camadas"]]
    if any(tuple(c.get(k) for k in chave) in exemplo for c in caso["camadas"]):
        A.insert(0, "SOLO DE EXEMPLO: há camada com os valores de exemplo do app; o resultado não serve para projeto.")
    sap = caso["sapatas"]
    sem = [s["nome"] for s in sap if not s["carga_kN"]]
    if sem:
        A.append(f"sem carga, entram só com o peso próprio: {', '.join(sem[:10])}{'…' if len(sem) > 10 else ''}.")
    for s in sap:
        lado = max(s["L"], s["W"])
        if dom["profundidade"] + s["cz"] < 2.99 * lado:
            A.append(f"{s['nome']}: menos de 3 × o maior lado até o fundo do modelo; o recalque sai menor que o real.")
        borda = min(min(x - dom["xmin"], dom["xmax"] - x, y - dom["ymin"], dom["ymax"] - y) for x, y in s["cantos"])
        if borda < 1.99 * lado:
            A.append(f"{s['nome']}: borda do modelo a {br(borda)} m, menos de 2 × o maior lado; ela pode influenciar o resultado.")
    if any(s["cz"] < 0 for s in sap):
        A.append("sapatas enterradas: o solo acima da base fica no lugar, como reaterro igual ao terreno; a escavação não é simulada.")
    perto = []
    for i, a in enumerate(sap):
        for b in sap[i + 1:]:
            if abs(a["cz"] - b["cz"]) >= 0.05 and sobrepostas(a["cantos"], b["cantos"]):
                A.append(f"{a['nome']} e {b['nome']} se sobrepõem em planta, em cotas diferentes; confira.")
            if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) < 2 * (max(a["L"], a["W"]) + max(b["L"], b["W"])) / 2:
                perto.append(f"{a['nome']}–{b['nome']}")
    if perto:
        A.append(f"sapatas próximas, com efeito de grupo no recalque ({', '.join(perto[:5])}{'…' if len(perto) > 5 else ''}): "
                 "confira se a profundidade do modelo basta.")
    if caso["modelo"]["refino"] > 0.5:
        A.append("refino acima de 0,5: malha grossa sob as sapatas superestima a capacidade de carga.")
    if len(sap) > 20:
        A.append("mais de 20 sapatas: a curva carga × recalque sai só para as 20 primeiras.")
    return A


def derivados(caso):
    """Tudo o que o modelo precisa e não é entrada direta. Levanta ErroEntrada nos erros graves."""
    dom = dominio(caso)
    conferir(caso, dom)
    m = caso["modelo"]
    cams = EE.camadas_com_cotas(caso, dom["profundidade"])
    E, mats, sap = EE.E_nbr6118(m["fck_MPa"]), {}, []
    for s in caso["sapatas"]:
        g = round(peso_liquido(s, cams, caso["nivel_agua"], m["gamma_concreto"]), 3)
        nome = mats.setdefault((s["d"], g), f"Sapata_{len(mats) + 1}")
        area, F = s["L"] * s["W"], s["carga_kN"] * m["fator_carga"]
        sap.append(dict(s, area=area, F=F, q=F / area, q_servico=s["carga_kN"] / area, material=nome))
    return {"dominio": dom, "camadas": cams, "E": E, "sapatas": sap, "fator_malha": EE.PRESETS_MALHA[m["malha"]],
            "materiais": [{"nome": n, "d": d, "gamma": g, "E": E, "nu": m["nu"]} for (d, g), n in mats.items()],
            "avisos": avisos(caso, dom)}


def resumo(caso, der):
    d, m = der["dominio"], caso["modelo"]
    L = [f"Caso: {caso['id']}   ({len(der['sapatas'])} sapatas)",
         f"Domínio: x {br(d['xmin'])} a {br(d['xmax'])}, y {br(d['ymin'])} a {br(d['ymax'])}, profundidade "
         f"{br(d['profundidade'])} m;  NA em z = {br(caso['nivel_agua'])} m",
         f"Malha {m['malha']} ({br(der['fator_malha'], 3)}), refino nas sapatas {br(m['refino'], 3)}", "Camadas:"]
    for c in der["camadas"]:
        L.append(f"  {c['nome'][:22]:<22} z {br(c['z_topo'])} a {br(c['z_base'])}  γ {br(c['gamma_unsat'], 1)}/"
                 f"{br(c['gamma_sat'], 1)}")
        L.append("      " + EE.txt_camada(c))
    L.append(f"Sapatas como placa elástica: E = Ecs (NBR 6118:2014, 8.2.8) com fck = {br(m['fck_MPa'], 0)} MPa e "
             f"αE = 1,0: {br(der['E'] / 1000, 0)} MPa")
    L += [f"  {x['nome']}: d {br(x['d'])} m, γ {br(x['gamma'])} kN/m³ (concreto menos o solo que a placa ocupa)" for x in der["materiais"]]
    L.append(f"  {'nome':<8}{'x':>9}{'y':>9}{'base z':>8}{'L':>7}{'W':>7}{'rot':>6}{'carga kN':>10}{'tensão kPa':>12}  material")
    for s in der["sapatas"]:
        L.append(f"  {s['nome'][:7]:<8}{br(s['x']):>9}{br(s['y']):>9}{br(s['cz']):>8}{br(s['L']):>7}{br(s['W']):>7}"
                 f"{br(s['rot_graus'], 1):>6}{br(s['carga_kN'], 1):>10}{br(s['q_servico'], 1):>12}  {s['material']}")
    L.append(f"Fase Carga: até {br(m['fator_carga'])} × a carga de serviço, em pelo menos {int(m['passos'])} passos; total de "
             f"serviço {br(sum(s['carga_kN'] for s in der['sapatas']), 0)} kN")
    if der["avisos"]:
        L += ["Avisos:"] + ["  - " + a for a in der["avisos"]]
    return "\n".join(L)
