# -*- coding: utf-8 -*-
"""Caso de estacas: valores padrão, leitura (JSON do caso ou contrato do app de locação), conferências e valores
calculados (peso efetivo, módulo de elasticidade, resistência lateral e de ponta, domínio, blocos).

Convenções (iguais às de sapata/ e do contrato v1 da locação):
  unidades m, kN, dia; z = 0 na superfície do terreno, negativo para baixo; estaca vertical do topo (z_topo) à
  ponta (z_topo - comprimento). O embedded beam é desenhado do TOPO para a PONTA, então "start" = topo.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

from .contrato_locacao import DRENAGENS, MODELOS_SOLO, problemas_camada

# Presets do GUI de malha (lidos no histórico de comandos do PLAXIS 3D 2024.2, ver sapata/)
PRESETS_MALHA = {"very coarse": 0.1, "coarse": 0.075, "medium": 0.05, "fine": 0.035, "very fine": 0.025}

PADRAO = {
    "id": "estacas_exemplo",
    "titulo": "PLAXIS 3D: estacas (embedded beam)",
    "empresa": "",
    "nivel_agua": -3.0,
    "dominio": None,            # None = automático; ou {"xmin","xmax","ymin","ymax","profundidade"}
    "camadas": [
        {"nome": "Argila arenosa", "espessura": 6.0, "gamma_unsat": 17.0, "gamma_sat": 18.0, "E": 15000.0,
         "nu": 0.30, "c": 10.0, "phi": 25.0, "psi": 0.0, "qs": 40.0, "qb": 0.0},
        {"nome": "Areia compacta", "espessura": 24.0, "gamma_unsat": 18.0, "gamma_sat": 20.0, "E": 60000.0,
         "nu": 0.30, "c": 1.0, "phi": 33.0, "psi": 3.0, "qs": 90.0, "qb": 3000.0},
    ],
    "estaca": {
        "fck": 25.0,             # MPa; usado se E ficar em branco (NBR 6118, Ecs)
        "E": None,               # kN/m2
        "gamma_concreto": 25.0,  # kN/m3
        "gamma": None,           # kN/m3 do embedded beam; None = gamma_concreto - gamma médio do solo (como no tutorial)
        "resistencia": "camadas",   # "camadas" (qs e qb de cada camada) ou "manual"
        "TSkinStartMax": None, "TSkinEndMax": None, "FMax": None,   # usados no modo "manual" (kN/m, kN/m, kN)
    },
    "estacas": [
        {"nome": "E1", "x": 0.0, "y": 0.0, "z_topo": 0.0, "comprimento": 12.0, "D": 0.5, "carga_kN": 800.0, "grupo": ""},
    ],
    "blocos": {"criar": True, "espessura": 1.0, "folga": 0.15, "E": None, "gamma": 25.0, "nu": 0.2,
               "carga": "distribuida"},     # "distribuida" (surface load no bloco) ou "pontual" (no centro)
    "carga": {"fator": 1.0, "passos": 20, "carga_padrao_kN": 500.0},
    "malha": {"nome": "medium"},
    "folga_lateral": None,      # None = automático (domínio)
    "abaixo_da_ponta": None,    # None = automático (domínio)
}


class ErroEntrada(ValueError):
    pass


def br(x, casas=2):
    if x is None:
        return "-"
    s = f"{x:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if "," in s:
        s = s.rstrip("0").rstrip(",")
    return s if s != "-0" else "0"


def padrao():
    return copy.deepcopy(PADRAO)


def mesclar(base, novo):
    """Mescla dicionários (o novo vence); listas são trocadas inteiras."""
    out = copy.deepcopy(base)
    for k, v in (novo or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = mesclar(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def ler(caminho):
    with open(caminho, encoding="utf-8-sig") as fh:
        dados = json.load(fh)
    if dados.get("formato") == "locacao-fundacoes-plaxis3d":
        return de_locacao(dados)[0]
    return mesclar(padrao(), dados)


def salvar(caso, caminho):
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as fh:
        json.dump(caso, fh, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------- importação do app de locação
def de_locacao(dados_ou_caminho, base=None):
    """Troca as estacas do caso pelas do contrato v1 do app de locação. Devolve (caso, avisos).
    Sapatas do contrato são ignoradas aqui (vão para o modelador de sapatas).
    Se o contrato traz o solo, ele vale sobre o do caso base. Sem solo no contrato e sem caso base, o caso sai com
    "solo_de_exemplo": True e o programa se recusa a calcular."""
    from . import contrato_locacao as CL
    if isinstance(dados_ou_caminho, (str, Path)):
        loc = CL.carregar(str(dados_ou_caminho))
    else:
        loc = CL.ler_dict(dados_ou_caminho)
    caso = copy.deepcopy(base or padrao())
    avisos = list(loc.avisos)
    if loc.sapatas:
        avisos.append(f"{len(loc.sapatas)} sapata(s) no arquivo de locação foram ignoradas (este programa só modela estacas).")
    if not loc.estacas:
        raise ErroEntrada("o arquivo de locação não tem estacas")
    caso["estacas"] = [{"nome": e.nome, "x": e.x, "y": e.y, "z_topo": e.z_topo, "comprimento": e.comprimento,
                        "D": e.D, "carga_kN": e.carga_kN, "grupo": e.grupo,
                        "x_global": e.x_global, "y_global": e.y_global} for e in loc.estacas]
    caso["origem_global"] = list(loc.origem_global)
    if loc.dominio_sugerido and not caso.get("dominio"):
        d = loc.dominio_sugerido
        caso["dominio_locacao"] = {"xmin": d.xmin, "xmax": d.xmax, "ymin": d.ymin, "ymax": d.ymax,
                                   "profundidade": d.profundidade}
    if loc.solo:
        caso["camadas"] = copy.deepcopy(loc.solo["camadas"])
        caso["nivel_agua"] = loc.solo["nivel_agua"]
        caso.pop("solo_de_exemplo", None)
    elif base is None:
        caso["solo_de_exemplo"] = True
        avisos.append("sem solo no arquivo: o resumo usa o SOLO DE EXEMPLO do programa.")
    m = loc.modelo_estacas
    for chave, (grupo, campo) in {"fck_MPa": ("estaca", "fck"), "bloco_espessura": ("blocos", "espessura"),
                                  "bloco_folga": ("blocos", "folga"), "fator_carga": ("carga", "fator"),
                                  "passos": ("carga", "passos")}.items():
        if m.get(chave) is not None:
            caso[grupo][campo] = m[chave]
    if m.get("malha"):
        if m["malha"] not in PRESETS_MALHA:
            raise ErroEntrada(f"malha desconhecida: {m['malha']}")
        caso["malha"] = {"nome": m["malha"]}
    if loc.nome:
        caso["id"] = _slug(loc.nome) + "_estacas"
    return caso, avisos


def _slug(t):
    import unicodedata
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode()
    out = "".join(c if c.isalnum() or c in "-_" else "_" for c in t).strip("_")
    return out or "caso"


# ---------------------------------------------------------------------- cálculos
def E_nbr6118(fck, alfa_E=1.0):
    """Módulo secante Ecs (kN/m2) pela NBR 6118:2014, item 8.2.8, para fck <= 50 MPa:
    Eci = alfa_E * 5600 * sqrt(fck); alfa_i = 0,8 + 0,2 * fck / 80 <= 1,0; Ecs = alfa_i * Eci (MPa)."""
    eci = alfa_E * 5600.0 * math.sqrt(fck)
    ai = min(0.8 + 0.2 * fck / 80.0, 1.0)
    return ai * eci * 1000.0


def camadas_com_cotas(caso, profundidade=None):
    """Camadas com z_topo e z_base; a última vai até o fundo do modelo (se a profundidade for dada)."""
    out, z = [], 0.0
    for i, c in enumerate(caso["camadas"]):
        c2 = dict(c)
        c2["z_topo"] = z
        z -= c["espessura"]
        c2["z_base"] = z
        out.append(c2)
    if profundidade is not None and out:
        out = [c for c in out if c["z_topo"] > -profundidade + 1e-9]      # camadas abaixo do fundo do modelo saem
        out[-1]["z_base"] = -profundidade
        out[-1]["espessura_modelo"] = out[-1]["z_topo"] + profundidade
    return out


def _trechos(cams, zt, zp):
    """Trechos da estaca (topo zt > ponta zp) em cada camada: [(camada, s0, s1)] com s = profundidade ao longo da
    estaca a partir do topo. Abaixo da última camada, vale a última."""
    out = []
    for i, c in enumerate(cams):
        zt_c = c["z_topo"]
        zb_c = c["z_base"] if i < len(cams) - 1 else -1e9
        a, b = min(zt, zt_c), max(zp, zb_c)
        if a - b > 1e-9:
            out.append((c, zt - a, zt - b))
    return out


def gamma_medio_solo(cams, zt, zp, zw):
    """Peso específico médio do solo ao longo da estaca: γ_sat abaixo do NA e γ_unsat acima."""
    tot = 0.0
    for c, s0, s1 in _trechos(cams, zt, zp):
        za, zb = zt - s0, zt - s1      # za > zb
        acima = max(0.0, za - max(zb, zw)) if za > zw else 0.0
        abaixo = (za - zb) - acima
        tot += acima * c["gamma_unsat"] + abaixo * c["gamma_sat"]
    return tot / (zt - zp)


def ajuste_linear(trechos_T, L):
    """Reta T(s) = a + b·s por mínimos quadrados sobre a distribuição em degraus T_i em [s0, s1].
    Preserva a integral (atrito total). Devolve (T_inicio, T_fim, atrito_total_degraus)."""
    I0, I1, I2, F0, F1 = L, L * L / 2.0, L ** 3 / 3.0, 0.0, 0.0
    for T, s0, s1 in trechos_T:
        F0 += T * (s1 - s0)
        F1 += T * (s1 * s1 - s0 * s0) / 2.0
    det = I0 * I2 - I1 * I1
    b = (I0 * F1 - I1 * F0) / det
    a = (F0 - b * I1) / I0
    ts, te = a, a + b * L
    if ts < 0:          # mantém o total com a ponta que sobra
        ts, te = 0.0, 2.0 * F0 / L
    elif te < 0:
        ts, te = 2.0 * F0 / L, 0.0
    return ts, te, F0


def resistencias(caso, est, cams):
    """T_skin,start,max, T_skin,end,max (kN/m) e F_max (kN) de uma estaca, com a memória do cálculo."""
    p = caso["estaca"]
    D, zt, L = est["D"], est["z_topo"], est["comprimento"]
    zp = zt - L
    per, area = math.pi * D, math.pi * D * D / 4.0
    ov = {k: est.get(k) for k in ("TSkinStartMax", "TSkinEndMax", "FMax")}
    if p["resistencia"] == "manual" or all(v is not None for v in ov.values()):
        ts = ov["TSkinStartMax"] if ov["TSkinStartMax"] is not None else p["TSkinStartMax"]
        te = ov["TSkinEndMax"] if ov["TSkinEndMax"] is not None else p["TSkinEndMax"]
        fm = ov["FMax"] if ov["FMax"] is not None else p["FMax"]
        if None in (ts, te, fm):
            raise ErroEntrada(f"{est['nome']}: no modo manual informe TSkinStartMax, TSkinEndMax e FMax")
        return {"TSkinStartMax": ts, "TSkinEndMax": te, "FMax": fm, "Rl": (ts + te) / 2 * L, "Rp": fm,
                "memoria": "valores informados"}
    tr = _trechos(cams, zt, zp)
    degraus = [(c["qs"] * per, s0, s1) for c, s0, s1 in tr]
    ts, te, Rl = ajuste_linear(degraus, L)
    c_ponta = tr[-1][0]
    fm = c_ponta["qb"] * area
    mem = "; ".join(f"{c['nome']}: q_s = {br(c['qs'], 1)} kPa × π·D = {br(c['qs'] * per, 1)} kN/m em "
                    f"{br(s1 - s0)} m" for c, s0, s1 in tr)
    mem += (f"; reta por mínimos quadrados: T_início = {br(ts, 1)} kN/m, T_fim = {br(te, 1)} kN/m "
            f"(atrito total {br(Rl, 0)} kN); ponta em {c_ponta['nome']}: q_b = {br(c_ponta['qb'], 0)} kPa × "
            f"π·D²/4 = {br(fm, 0)} kN")
    return {"TSkinStartMax": round(ts, 3), "TSkinEndMax": round(te, 3), "FMax": round(fm, 3), "Rl": Rl, "Rp": fm,
            "memoria": mem}


def dominio(caso):
    """Domínio adotado. Prioridade: informado > sugerido pelo app de locação > automático:
    folga lateral = max(10·D_max, 0,5·L_max, 5 m) além das estacas e blocos;
    fundo = ponta mais funda + max(5 m, 0,5·L_max)."""
    if caso.get("dominio"):
        d = dict(caso["dominio"])
        d["fonte"] = "informado"
        return d
    est = caso["estacas"]
    Dm = max(e["D"] for e in est)
    Lm = max(e["comprimento"] for e in est)
    xs = [e["x"] for e in est]
    ys = [e["y"] for e in est]
    folga = caso.get("folga_lateral") or max(10 * Dm, 0.5 * Lm, 5.0)
    extra = Dm / 2 + (caso["blocos"]["folga"] if caso["blocos"]["criar"] else 0.0)
    ponta = min(e["z_topo"] - e["comprimento"] for e in est)
    abaixo = caso.get("abaixo_da_ponta") or max(5.0, 0.5 * Lm)
    d = {"xmin": min(xs) - extra - folga, "xmax": max(xs) + extra + folga,
         "ymin": min(ys) - extra - folga, "ymax": max(ys) + extra + folga,
         "profundidade": math.ceil(-ponta + abaixo), "fonte": "automático"}
    dl = caso.get("dominio_locacao")
    if dl and caso.get("folga_lateral") is None and caso.get("abaixo_da_ponta") is None:
        d = dict(dl)
        d["profundidade"] = max(dl["profundidade"], math.ceil(-ponta + 2.0))
        d["fonte"] = "sugerido pelo app de locação"
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}


def blocos(caso):
    """Um bloco (placa) por grupo não vazio: retângulo das estacas ± (D/2 + folga), em z = topo das estacas."""
    if not caso["blocos"]["criar"]:
        return []
    grupos = {}
    for e in caso["estacas"]:
        g = (e.get("grupo") or "").strip()
        if g:
            grupos.setdefault(g, []).append(e)
    out = []
    for g, es in grupos.items():
        f = caso["blocos"]["folga"]
        x0 = min(e["x"] - e["D"] / 2 for e in es) - f
        x1 = max(e["x"] + e["D"] / 2 for e in es) + f
        y0 = min(e["y"] - e["D"] / 2 for e in es) - f
        y1 = max(e["y"] + e["D"] / 2 for e in es) + f
        zs = {round(e["z_topo"], 4) for e in es}
        carga = sum(e.get("carga_kN") or 0.0 for e in es) or caso["carga"]["carga_padrao_kN"] * len(es)
        out.append({"grupo": g, "estacas": [e["nome"] for e in es], "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                    "z": max(zs), "zs": sorted(zs), "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2,
                    "area": (x1 - x0) * (y1 - y0), "carga_kN": carga})
    return out


def derivados(caso):
    """Tudo que o modelo precisa e que não é entrada direta. Levanta ErroEntrada nos erros graves."""
    conferir(caso)
    dom = dominio(caso)
    cams = camadas_com_cotas(caso, dom["profundidade"])
    p = caso["estaca"]
    E = p["E"] if p["E"] else E_nbr6118(p["fck"])
    mem_E = (f"E = {br(E, 0)} kN/m² (informado)" if p["E"] else
             f"E = Ecs (NBR 6118:2014, 8.2.8) com fck = {br(p['fck'], 0)} MPa e αE = 1,0: {br(E / 1000, 0)} MPa")
    estacas, mats, chave_mat = [], [], {}
    for e in caso["estacas"]:
        zt, zp = e["z_topo"], e["z_topo"] - e["comprimento"]
        gs = gamma_medio_solo(cams, zt, zp, caso["nivel_agua"])
        gam = p["gamma"] if p["gamma"] is not None else max(p["gamma_concreto"] - gs, 0.0)
        r = resistencias(caso, e, cams)
        k = (round(e["D"], 4), round(E, 1), round(gam, 3), r["TSkinStartMax"], r["TSkinEndMax"], r["FMax"])
        if k not in chave_mat:
            chave_mat[k] = f"Estaca_{len(chave_mat) + 1}"
            mats.append({"nome": chave_mat[k], "D": e["D"], "E": E, "gamma": gam, "TSkinStartMax": r["TSkinStartMax"],
                         "TSkinEndMax": r["TSkinEndMax"], "FMax": r["FMax"]})
        estacas.append(dict(e, z_ponta=zp, gamma_solo=gs, gamma_eb=gam, material=chave_mat[k],
                            Rl=r["Rl"], Rp=r["Rp"], R_total=r["Rl"] + r["Rp"], memoria_R=r["memoria"]))
    bl = blocos(caso)
    Eb = caso["blocos"]["E"] or E
    em_bloco = {n for b in bl for n in b["estacas"]}
    cargas = []
    fator = caso["carga"]["fator"]
    for b in bl:
        cargas.append({"tipo": "bloco_" + caso["blocos"]["carga"], "alvo": b["grupo"], "x": b["cx"], "y": b["cy"],
                       "z": b["z"], "F": b["carga_kN"] * fator, "q": b["carga_kN"] * fator / b["area"]})
    for e in estacas:
        if e["nome"] in em_bloco:
            continue
        F = (e.get("carga_kN") or caso["carga"]["carga_padrao_kN"]) * fator
        cargas.append({"tipo": "estaca_pontual", "alvo": e["nome"], "x": e["x"], "y": e["y"], "z": e["z_topo"], "F": F})
    malha = caso["malha"]
    fator_malha = malha.get("fator") or PRESETS_MALHA.get(malha.get("nome", "medium"), 0.05)
    return {"dominio": dom, "camadas": cams, "E_estaca": E, "memoria_E": mem_E, "estacas": estacas,
            "materiais": mats, "blocos": bl, "E_bloco": Eb, "cargas": cargas, "fator_malha": fator_malha,
            "avisos": avisos(caso, dom, estacas, bl)}


def conferir(caso):
    erros = []
    if not caso.get("estacas"):
        erros.append("nenhuma estaca")
    if not caso.get("camadas"):
        erros.append("nenhuma camada")
    for c in caso.get("camadas", []):
        erros += [f"camada {c.get('nome')}: {x}" for x in problemas_camada(c)]
    nomes = set()
    for e in caso.get("estacas", []):
        n = e.get("nome")
        if n in nomes:
            erros.append(f"nome de estaca repetido: {n}")
        nomes.add(n)
        if not (e.get("D", 0) > 0 and e.get("comprimento", 0) > 0):
            erros.append(f"{n}: D e comprimento precisam ser > 0")
        if e.get("z_topo", 0) > 0:
            erros.append(f"{n}: topo acima do terreno (z_topo > 0)")
    if caso["carga"]["passos"] < 1:
        erros.append("passos de carga >= 1")
    if erros:
        raise ErroEntrada("; ".join(erros))


def der_camadas(caso, dom):
    return camadas_com_cotas(caso, dom["profundidade"])


def txt_camada(c):
    """'Hardening Soil, Drained: E50 40.000  Eoed ...' com os parâmetros do modelo da camada."""
    mod = c.get("modelo") or "MC"
    return (f"{MODELOS_SOLO[mod]['nome']}, {DRENAGENS[c.get('drenagem') or 'D']}: " +
            "  ".join(f"{k} {br(c[k], 6)}" for k in MODELOS_SOLO[mod]["campos"]))


def avisos(caso, dom, estacas, bl):
    A = []
    if caso.get("solo_de_exemplo"):
        A.append("SOLO DE EXEMPLO: informe as camadas na aba Solo do app de locação antes de calcular.")
    for c in der_camadas(caso, dom):
        mod = c.get("modelo") or "MC"
        if "c" in MODELOS_SOLO[mod]["campos"] and c["c"] < 0.1:
            A.append(f"camada {c['nome']}: c' = {br(c['c'])} kPa entra no PLAXIS como 0,1 kPa (estabilidade numérica).")
        if mod in ("HS", "HSsmall") and c["Eur"] < 2 * c["E50"]:
            A.append(f"camada {c['nome']}: Eur < 2·E50; o PLAXIS pode recusar a combinação.")
        if mod == "MCC":
            A.append(f"camada {c['nome']}: Modified Cam-Clay tem resistência nula perto da superfície (tensões baixas); "
                     "confira a convergência.")
    fora = len(caso["camadas"]) - len(camadas_com_cotas(caso, dom["profundidade"]))
    if fora:
        A.append(f"{fora} camada(s) abaixo do fundo do modelo não entram; aumente a profundidade se precisar delas.")
    for e in estacas:
        if e["z_ponta"] <= -dom["profundidade"] + 1.0:
            A.append(f"{e['nome']}: ponta a menos de 1 m do fundo do modelo; aumente a profundidade.")
        for k, lim in (("x", ("xmin", "xmax")), ("y", ("ymin", "ymax"))):
            if not (dom[lim[0]] + e["D"] < e[k] < dom[lim[1]] - e["D"]):
                A.append(f"{e['nome']}: fora do domínio ou colada na borda em {k}.")
        bordas = min(e["x"] - dom["xmin"], dom["xmax"] - e["x"], e["y"] - dom["ymin"], dom["ymax"] - e["y"])
        if bordas < 5 * e["D"]:
            A.append(f"{e['nome']}: borda a {br(bordas)} m (< 5·D); a borda pode influenciar o recalque.")
    for b in bl:
        if len(b["zs"]) > 1:
            A.append(f"bloco {b['grupo']}: estacas com topos diferentes {b['zs']}; o bloco fica no mais alto.")
        if len(b["estacas"]) == 1:
            A.append(f"bloco {b['grupo']}: só uma estaca.")
    ests = caso["estacas"]
    for i in range(len(ests)):
        for j in range(i + 1, len(ests)):
            a, b = ests[i], ests[j]
            s = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
            d = max(a["D"], b["D"])
            if s < 2.5 * d:
                A.append(f"{a['nome']} e {b['nome']} a {br(s)} m entre eixos ({br(s / d)} D); prática usual >= 2,5 a 3 D.")
    if len(ests) > 200:
        A.append(f"{len(ests)} estacas: modelo grande; confira memória e tempo de cálculo.")
    return A


# ---------------------------------------------------------------------- resumo
def resumo(caso, der):
    d = der["dominio"]
    L = []
    L.append(f"Caso: {caso['id']}   ({len(der['estacas'])} estacas, {len(der['blocos'])} blocos, "
             f"{len(der['materiais'])} materiais de estaca)")
    L.append(f"Domínio ({d['fonte']}): x {br(d['xmin'])} a {br(d['xmax'])}, y {br(d['ymin'])} a {br(d['ymax'])}, "
             f"profundidade {br(d['profundidade'])} m;  NA em z = {br(caso['nivel_agua'])} m;  malha "
             f"{caso['malha'].get('nome', '')} ({br(der['fator_malha'], 3)})")
    L.append("Camadas:")
    for c in der["camadas"]:
        L.append(f"  {c['nome'][:22]:<22} z {br(c['z_topo'])} a {br(c['z_base'])}  γ {br(c['gamma_unsat'], 1)}/"
                 f"{br(c['gamma_sat'], 1)}  q_s {br(c['qs'], 0)}  q_b {br(c['qb'], 0)}")
        L.append("      " + txt_camada(c))
    L.append("Estacas: " + der["memoria_E"])
    for m in der["materiais"]:
        L.append(f"  {m['nome']}: D {br(m['D'])} m, γ {br(m['gamma'], 2)} kN/m³, T_início {br(m['TSkinStartMax'], 1)} "
                 f"kN/m, T_fim {br(m['TSkinEndMax'], 1)} kN/m, F_max {br(m['FMax'], 0)} kN")
    L.append(f"  {'nome':<8}{'x':>9}{'y':>9}{'z topo':>8}{'L':>7}{'D':>6}  material   R_lat   R_ponta  R_total  grupo")
    for e in der["estacas"][:60]:
        L.append(f"  {e['nome'][:7]:<8}{br(e['x']):>9}{br(e['y']):>9}{br(e['z_topo']):>8}{br(e['comprimento']):>7}"
                 f"{br(e['D']):>6}  {e['material']:<10}{br(e['Rl'], 0):>6}{br(e['Rp'], 0):>9}{br(e['R_total'], 0):>9}  "
                 f"{e.get('grupo') or ''}")
    if len(der["estacas"]) > 60:
        L.append(f"  ... mais {len(der['estacas']) - 60} estacas")
    for b in der["blocos"]:
        L.append(f"Bloco {b['grupo']}: {br(b['x1'] - b['x0'])} × {br(b['y1'] - b['y0'])} × "
                 f"{br(caso['blocos']['espessura'])} m em z = {br(b['z'])}; estacas {', '.join(b['estacas'])}")
    tot = sum(c["F"] for c in der["cargas"])
    L.append(f"Cargas (fator {br(caso['carga']['fator'])}, {caso['carga']['passos']} passos no mínimo): "
             f"{len(der['cargas'])} pontos, total {br(tot, 0)} kN")
    if der["avisos"]:
        L.append("Avisos:")
        L.extend("  - " + a for a in der["avisos"])
    return "\n".join(L)
