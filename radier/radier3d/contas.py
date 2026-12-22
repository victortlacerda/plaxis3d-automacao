# -*- coding: utf-8 -*-
"""Radier: leitura do contrato v1, conferências e contas (geometria, peso, cargas, domínio). Não fala com o PLAXIS.

Definição de um radier (lista "radiers" do contrato; também em locacao-fundacoes/CONTRATO.md):
  nome             texto, sem repetir
  contorno         [[x, y], ...] em coordenadas locais, 3 vértices ou mais, sem cruzar os próprios lados
  z                cota da base do radier (contato com o solo), que é o plano da placa; <= 0
  d                espessura (m)
  E | fck_MPa      módulo (kN/m2) ou, sem ele, Ecs da NBR 6118 pelo fck (padrão 25 MPa)
  nu, gamma        0,2 e 25 kN/m3
  q_kPa            carga distribuída na área toda, positiva para baixo
  pilares          [{"nome", "x", "y", "N_kN"}], N positivo para baixo
  interface        interface solo-placa sob o radier (padrão false)
  escavar          remove o solo acima da base (padrão false: o solo acima fica)
  ligacao_estacas  "rigida", "rotulada" ou "livre"; só o radier estaqueado usa
"""
from __future__ import annotations

import copy
import json
import math

from estacas3d import contrato_locacao as CL
from estacas3d import entrada as E
from estacas3d.entrada import ErroEntrada, br

PADRAO_RADIER = {"z": 0.0, "d": 0.6, "E": None, "fck_MPa": 25.0, "nu": 0.2, "gamma": 25.0, "q_kPa": 0.0, "pilares": [],
                 "interface": False, "escavar": False, "ligacao_estacas": "rigida"}
PADRAO_MODELO = {"fator_carga": 1.0, "passos": 20, "malha": "medium", "refino": 0.5}
LIGACOES = ("rigida", "rotulada", "livre")


# ---------------------------------------------------------------------- geometria
def vertices_retangulo(cx, cy, Lx, Ly, rot_graus=0.0):
    """Vértices, no sentido anti-horário, de um retângulo de centro (cx, cy) girado rot_graus a partir de x."""
    return [list(p) for p in CL._cantos(cx, cy, Lx, Ly, rot_graus)]


def area_assinada(P):
    return sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P))) / 2.0


def area(P):
    return abs(area_assinada(P))


def centroide(P):
    x0, y0 = P[0]                     # referência no 1º vértice: evita perda de precisão com coordenadas grandes
    A = cx = cy = 0.0
    for i in range(len(P)):
        x1, y1, x2, y2 = P[i - 1][0] - x0, P[i - 1][1] - y0, P[i][0] - x0, P[i][1] - y0
        k = x1 * y2 - x2 * y1
        A, cx, cy = A + k, cx + (x1 + x2) * k, cy + (y1 + y2) * k
    return x0 + cx / (3 * A), y0 + cy / (3 * A)


def distancia_borda(x, y, P):
    """Distância do ponto à borda: positiva dentro do contorno, negativa fora."""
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


def ponto_central(P):
    """Centroide, ou o ponto interno mais longe da borda quando o centroide cai fora (contorno em L ou U)."""
    cx, cy = centroide(P)
    if distancia_borda(cx, cy, P) > 0:
        return cx, cy
    xs, ys = [p[0] for p in P], [p[1] for p in P]
    grade = [(min(xs) + (i + .5) * (max(xs) - min(xs)) / 40, min(ys) + (j + .5) * (max(ys) - min(ys)) / 40)
             for i in range(40) for j in range(40)]
    return max(grade, key=lambda p: distancia_borda(p[0], p[1], P))


def largura_minima(P):
    """Menor largura do contorno (entre retas paralelas a um dos lados); é o B do radier."""
    B = float("inf")
    for i in range(len(P)):
        (x1, y1), (x2, y2) = P[i - 1], P[i]
        L = math.hypot(x2 - x1, y2 - y1)
        s = [((x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)) / L for x, y in P]
        B = min(B, max(s) - min(s))
    return B


def _cruza(a, b, c, d):
    """Os segmentos ab e cd têm ponto em comum?"""
    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-9 else (1 if v > 0 else -1)

    def no_meio(p, q, r):
        return min(p[0], q[0]) - 1e-9 <= r[0] <= max(p[0], q[0]) + 1e-9 and min(p[1], q[1]) - 1e-9 <= r[1] <= max(p[1], q[1]) + 1e-9
    o1, o2, o3, o4 = o(a, b, c), o(a, b, d), o(c, d, a), o(c, d, b)
    return (o1 != o2 and o3 != o4) or (o1 == 0 and no_meio(a, b, c)) or (o2 == 0 and no_meio(a, b, d)) \
        or (o3 == 0 and no_meio(c, d, a)) or (o4 == 0 and no_meio(c, d, b))


def cruza_a_si(P):
    n = len(P)
    return any(_cruza(P[i], P[(i + 1) % n], P[j], P[(j + 1) % n])
               for i in range(n) for j in range(i + 2, n) if (j + 1) % n != i)


def sobrepostos(P, Q):
    n, m = len(P), len(Q)
    return any(_cruza(P[i], P[(i + 1) % n], Q[j], Q[(j + 1) % m]) for i in range(n) for j in range(m)) \
        or distancia_borda(*P[0], Q) > 0 or distancia_borda(*Q[0], P) > 0


# ---------------------------------------------------------------------- leitura
def _num(v, onde, campo, minimo=None, estrito=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ErroEntrada(f"{onde}: {campo} não é número ({v!r})")
    if minimo is not None and (v <= minimo if estrito else v < minimo):
        raise ErroEntrada(f"{onde}: {campo} precisa ser {'>' if estrito else '>='} {br(minimo)}")
    return float(v)


def _bool(v, onde, campo):
    if not isinstance(v, bool):
        raise ErroEntrada(f"{onde}: {campo} precisa ser true ou false")
    return v


def ler_radiers(itens):
    """Lista "radiers" do contrato -> lista completa (com os padrões) e validada."""
    out, nomes = [], set()
    for i, orig in enumerate(itens or []):
        r = dict(copy.deepcopy(PADRAO_RADIER), **{k: v for k, v in orig.items() if v is not None})
        r["nome"] = str(r.get("nome") or f"R{i + 1}")
        onde = f"radier {r['nome']}"
        if r["nome"] in nomes:
            raise ErroEntrada(f"nome de radier repetido: {r['nome']}")
        nomes.add(r["nome"])
        P = []
        for p in r.get("contorno") or []:
            if not isinstance(p, (list, tuple)) or len(p) != 2:
                raise ErroEntrada(f"{onde}: vértice inválido no contorno ({p!r})")
            q = [_num(p[0], onde, "x do contorno"), _num(p[1], onde, "y do contorno")]
            if not P or math.dist(P[-1], q) > 1e-6:
                P.append(q)
        if len(P) > 1 and math.dist(P[0], P[-1]) <= 1e-6:
            P.pop()                               # contorno fechado repetindo o primeiro ponto
        if len(P) < 3 or area(P) < 1e-6:
            raise ErroEntrada(f"{onde}: o contorno precisa de 3 vértices ou mais e área maior que zero")
        if cruza_a_si(P):
            raise ErroEntrada(f"{onde}: o contorno cruza a si mesmo")
        r["contorno"] = P if area_assinada(P) > 0 else P[::-1]
        r["z"] = _num(r["z"], onde, "z")
        if r["z"] > 0:
            raise ErroEntrada(f"{onde}: base acima do terreno (z = {br(r['z'])} m)")
        r["d"] = _num(r["d"], onde, "d", 0, True)
        r["fck_MPa"] = _num(r["fck_MPa"], onde, "fck_MPa", 0, True)
        if r["E"] is not None:
            r["E"] = _num(r["E"], onde, "E", 0, True)
        elif r["fck_MPa"] > 50:
            raise ErroEntrada(f"{onde}: a fórmula de Ecs usada vale até fck = 50 MPa; informe E")
        r["nu"] = _num(r["nu"], onde, "nu", 0)
        if r["nu"] >= 0.5:
            raise ErroEntrada(f"{onde}: nu precisa ser < 0,5")
        r["gamma"] = _num(r["gamma"], onde, "gamma", 0)
        r["q_kPa"] = _num(r["q_kPa"], onde, "q_kPa", 0)
        for k in ("interface", "escavar"):
            r[k] = _bool(r[k], onde, k)
        if r["ligacao_estacas"] not in LIGACOES:
            raise ErroEntrada(f"{onde}: ligacao_estacas desconhecida ({r['ligacao_estacas']})")
        pil, usados = [], set()
        for j, p in enumerate(r["pilares"]):
            n = str(p.get("nome") or f"P{j + 1}")
            if n in usados:
                raise ErroEntrada(f"{onde}: pilar repetido: {n}")
            usados.add(n)
            q = {"nome": n, "x": _num(p.get("x"), f"{onde}, pilar {n}", "x"), "y": _num(p.get("y"), f"{onde}, pilar {n}", "y"),
                 "N_kN": _num(p.get("N_kN"), f"{onde}, pilar {n}", "N_kN", 0)}
            if distancia_borda(q["x"], q["y"], P) < -1e-6:
                raise ErroEntrada(f"{onde}: o pilar {n} está fora do contorno")
            pil.append(q)
        r["pilares"] = pil
        out.append(r)
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            if sobrepostos(out[i]["contorno"], out[j]["contorno"]):
                raise ErroEntrada(f"radiers {out[i]['nome']} e {out[j]['nome']} se sobrepõem ou se tocam em planta")
    return out


def de_contrato(dados):
    """Contrato v1 (dicionário) -> (caso, avisos). Sem solo no arquivo, para: não existe solo de exemplo aqui."""
    loc = CL.ler_dict(dados)
    radiers = ler_radiers(dados.get("radiers"))
    if not radiers:
        raise ErroEntrada("o arquivo não tem radier")
    if loc.solo is None:
        raise ErroEntrada("falta o solo: preencha as camadas na aba Solo")
    avisos = [a for a in loc.avisos if "sapata" not in a and "estaca" not in a]
    for lst, nome in ((loc.sapatas, "sapata(s)"), (loc.estacas, "estaca(s)")):
        if lst:
            avisos.append(f"{len(lst)} {nome} no arquivo ficaram de fora: este modelador só faz radier sem estacas.")
    # sem modelo_radier, aproveita as opções gerais que o app grava em modelo_estacas
    m = dict(PADRAO_MODELO)
    for fonte in (dados.get("modelo_estacas"), dados.get("modelo_radier")):
        m.update({k: v for k, v in (fonte or {}).items() if k in PADRAO_MODELO and v is not None})
    d = loc.dominio_sugerido
    caso = {"id": E._slug(loc.nome or "obra") + "_radier", "titulo": f"PLAXIS 3D: radier - {loc.nome}"[:80],
            "nivel_agua": loc.solo["nivel_agua"], "camadas": copy.deepcopy(loc.solo["camadas"]), "radiers": radiers,
            "modelo": m, "origem_global": list(loc.origem_global),
            "dominio": {k: getattr(d, k) for k in ("xmin", "xmax", "ymin", "ymax", "profundidade")} if d else None}
    return caso, avisos


def ler(caminho):
    """JSON do app (contrato v1) ou caso.json de uma rodada anterior -> (caso, avisos)."""
    with open(caminho, encoding="utf-8-sig") as fh:
        dados = json.load(fh)
    if dados.get("formato") == CL.FORMATO:
        return de_contrato(dados)
    if not dados.get("camadas"):
        raise ErroEntrada("o caso não tem as camadas do solo")
    dados["radiers"] = ler_radiers(dados.get("radiers"))
    if not dados["radiers"]:
        raise ErroEntrada("o caso não tem radier")
    dados["modelo"] = dict(PADRAO_MODELO, **(dados.get("modelo") or {}))
    dados.setdefault("id", "radier")
    return dados, []


# ---------------------------------------------------------------------- derivados
def derivar_radiers(radiers, camadas, nivel_agua, fator=1.0):
    """Acrescenta a cada radier: area, B, centro, E_kN_m2, memoria_E, gamma_placa, peso_kN, peso_aplicado_kN e carga_kN.

    peso_kN = gamma·d·área. O solo não tem furo no lugar do concreto: na parte enterrada, sem escavação, a placa entra com
    gamma menos o peso do solo que ocupa o mesmo volume (como o tutorial da Bentley faz com a estaca). peso_aplicado_kN é
    o que a placa leva no PLAXIS. carga_kN já tem o fator e não inclui o peso próprio.
    camadas: saída de estacas3d.entrada.camadas_com_cotas()."""
    out = []
    for r in radiers:
        P, A = r["contorno"], area(r["contorno"])
        Ec = r["E"] or E.E_nbr6118(r["fck_MPa"])
        g = r["gamma"]
        enterrado = 0.0 if r["escavar"] else min(r["d"], -r["z"])
        if enterrado > 1e-9:
            gs = E.gamma_medio_solo(camadas, r["z"] + enterrado, r["z"], nivel_agua)
            g = max(r["gamma"] - gs * enterrado / r["d"], 0.0)
        F = r["q_kPa"] * A + sum(p["N_kN"] for p in r["pilares"])
        cx, cy = ponto_central(P)
        out.append(dict(r, area=A, B=largura_minima(P), centro=[cx, cy], E_kN_m2=Ec, gamma_placa=g,
                        memoria_E="informado" if r["E"] else f"Ecs da NBR 6118:2014, 8.2.8, com fck = {br(r['fck_MPa'], 0)} MPa",
                        peso_kN=r["gamma"] * r["d"] * A, peso_aplicado_kN=g * r["d"] * A, carga_kN=F * fator))
    return out


def cargas(radiers, fator=1.0):
    """Cargas a criar no PLAXIS, já com o fator: uma por superfície e uma por pilar."""
    out = []
    for r in radiers:
        if r["q_kPa"] > 0:
            out.append({"tipo": "distribuida", "radier": r["nome"], "alvo": r["nome"], "q": r["q_kPa"] * fator,
                        "F": r["q_kPa"] * fator * area(r["contorno"])})
        for p in r["pilares"]:
            if p["N_kN"] > 0:
                out.append({"tipo": "pilar", "radier": r["nome"], "alvo": p["nome"], "x": p["x"], "y": p["y"], "z": r["z"],
                            "F": p["N_kN"] * fator})
    return out


def dominio(caso):
    """Domínio do caso (com a profundidade mínima de 1·B abaixo da base) ou automático: folga lateral 1,5·B (mín. 5 m) e
    fundo 2·B abaixo da base (mín. 5 m), com B = menor largura do maior radier. Mesma ordem do tutorial 1 da Bentley
    (18 × 18 m em 75 × 75 × 40 m)."""
    pts = [p for r in caso["radiers"] for p in r["contorno"]]
    B = max(largura_minima(r["contorno"]) for r in caso["radiers"])
    zmin = min(r["z"] for r in caso["radiers"])
    if caso.get("dominio"):
        d = dict(caso["dominio"], fonte="do arquivo")
        d["profundidade"] = max(d["profundidade"], math.ceil(-zmin + B))
        return d
    f = max(1.5 * B, 5.0)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return {"xmin": round(min(xs) - f, 3), "xmax": round(max(xs) + f, 3), "ymin": round(min(ys) - f, 3),
            "ymax": round(max(ys) + f, 3), "profundidade": math.ceil(-zmin + max(2 * B, 5.0)), "fonte": "automático"}


def derivados(caso):
    for c in caso["camadas"]:
        P = CL.problemas_camada(c, exige_estaca=False)
        if P:
            raise ErroEntrada(f"camada {c.get('nome')}: {'; '.join(P)}")
    m = caso["modelo"]
    _num(m["fator_carga"], "modelo", "fator_carga", 0, True)
    _num(m["passos"], "modelo", "passos", 1)
    _num(m["refino"], "modelo", "refino", 0, True)
    if m["refino"] > 1:
        raise ErroEntrada("modelo: refino precisa ficar entre 0 e 1 (1 = sem refino)")
    if m["malha"] not in E.PRESETS_MALHA:
        raise ErroEntrada(f"malha desconhecida: {m['malha']}")
    dom = dominio(caso)
    cams = E.camadas_com_cotas(caso, dom["profundidade"])
    rs = derivar_radiers(caso["radiers"], cams, caso["nivel_agua"], m["fator_carga"])
    for r in rs:
        if r["carga_kN"] <= 0:
            raise ErroEntrada(f"radier {r['nome']}: sem carga; informe a carga distribuída ou os pilares")
        for x, y in r["contorno"]:
            if not (dom["xmin"] < x < dom["xmax"] and dom["ymin"] < y < dom["ymax"]):
                raise ErroEntrada(f"radier {r['nome']}: vértice ({br(x)}; {br(y)}) fora do domínio ou na borda dele")
    return {"dominio": dom, "camadas": cams, "radiers": rs, "cargas": cargas(rs, m["fator_carga"]),
            "fator_malha": E.PRESETS_MALHA[m["malha"]], "avisos": avisos(caso, dom, rs)}


def avisos(caso, dom, rs):
    A = []
    for c in caso["camadas"]:
        if c.get("c") is not None and "c" in CL.MODELOS_SOLO[c.get("modelo") or "MC"]["campos"] and c["c"] < 0.1:
            A.append(f"camada {c['nome']}: c' = {br(c['c'])} kPa entra no PLAXIS como 0,1 kPa (estabilidade numérica).")
        if (c.get("drenagem") or "D") == "UA":
            A.append(f"camada {c['nome']}: não drenada; o recalque é o imediato, sem adensamento.")
    fora = len(caso["camadas"]) - len(E.camadas_com_cotas(caso, dom["profundidade"]))
    if fora:
        A.append(f"{fora} camada(s) abaixo do fundo do modelo não entram; aumente a profundidade se precisar delas.")
    for r in rs:
        n, B = r["nome"], r["B"]
        folga = min(min(x - dom["xmin"], dom["xmax"] - x, y - dom["ymin"], dom["ymax"] - y) for x, y in r["contorno"])
        if folga < B:
            A.append(f"radier {n}: borda do modelo a {br(folga)} m (menos que B = {br(B)} m); pode influenciar o recalque.")
        abaixo = dom["profundidade"] + r["z"]
        if abaixo < 1.5 * B:
            A.append(f"radier {n}: só {br(abaixo)} m de solo abaixo da base (menos que 1,5·B); o recalque tende a sair menor.")
        if r["d"] > B / 5:
            A.append(f"radier {n}: espessura maior que B/5; a placa pode não representar bem um bloco tão grosso.")
        if r["z"] < 0 and not r["escavar"]:
            A.append(f"radier {n}: o solo acima da base (até {br(-r['z'])} m) continua no modelo e ajuda a segurar o radier. "
                     "Marque a escavação se ele não vai existir.")
        if r["escavar"] and r["z"] < 0:
            A.append(f"radier {n}: a escavação de {br(-r['z'])} m é vertical e sem contenção; pode romper antes de o radier entrar.")
            if caso["nivel_agua"] > r["z"]:
                A.append(f"radier {n}: o nível d'água fica acima do fundo da escavação e o modelo não rebaixa a água; "
                         "confira as poropressões.")
        for i, p in enumerate(r["pilares"]):
            if distancia_borda(p["x"], p["y"], r["contorno"]) < r["d"]:
                A.append(f"radier {n}: pilar {p['nome']} a menos de uma espessura da borda.")
            for q in r["pilares"][i + 1:]:
                if math.dist((p["x"], p["y"]), (q["x"], q["y"])) < 1e-3:
                    A.append(f"radier {n}: pilares {p['nome']} e {q['nome']} no mesmo ponto.")
    return A


def resumo(caso, der):
    d, m = der["dominio"], caso["modelo"]
    L = [f"Caso: {caso['id']}   ({len(der['radiers'])} radier(s))",
         f"Domínio ({d['fonte']}): x {br(d['xmin'])} a {br(d['xmax'])}, y {br(d['ymin'])} a {br(d['ymax'])}, profundidade "
         f"{br(d['profundidade'])} m;  NA em z = {br(caso['nivel_agua'])} m;  malha {m['malha']}, refino no radier {br(m['refino'])}",
         "Camadas:"]
    for c in der["camadas"]:
        L += [f"  {c['nome'][:22]:<22} z {br(c['z_topo'])} a {br(c['z_base'])}  γ {br(c['gamma_unsat'], 1)}/{br(c['gamma_sat'], 1)}",
              "      " + E.txt_camada(c)]
    for r in der["radiers"]:
        L += [f"Radier {r['nome']}: {len(r['contorno'])} vértices, área {br(r['area'])} m², B {br(r['B'])} m, espessura "
              f"{br(r['d'])} m, base em z = {br(r['z'])} m",
              f"  E = {br(r['E_kN_m2'] / 1000, 0)} MPa ({r['memoria_E']}), ν {br(r['nu'])}, γ {br(r['gamma'])} kN/m³"
              + (f"; na placa entra {br(r['gamma_placa'])} kN/m³, descontado o solo no lugar do concreto"
                 if abs(r["gamma_placa"] - r["gamma"]) > 1e-9 else ""),
              f"  Interface sob a placa: {'sim' if r['interface'] else 'não'};  escavação até a base: {'sim' if r['escavar'] and r['z'] < 0 else 'não'}",
              f"  Peso próprio {br(r['peso_kN'], 0)} kN (aplicado {br(r['peso_aplicado_kN'], 0)} kN);  carga "
              f"{br(r['carga_kN'], 0)} kN com fator {br(m['fator_carga'])}, média {br(r['carga_kN'] / r['area'], 1)} kPa",
              f"  Distribuída {br(r['q_kPa'], 1)} kPa;  {len(r['pilares'])} pilar(es): "
              + (", ".join(f"{p['nome']} {br(p['N_kN'], 0)} kN" for p in r["pilares"][:40]) or "-")]
    if der["avisos"]:
        L += ["Avisos:"] + ["  - " + a for a in der["avisos"]]
    return "\n".join(L)
