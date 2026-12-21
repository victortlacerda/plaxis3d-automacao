# -*- coding: utf-8 -*-
"""Perguntas no terminal (Enter aceita o valor entre colchetes; vírgula ou ponto decimal), como em sapata/."""
from __future__ import annotations

import copy
import os
import re

from . import entrada as E

br = E.br


def _ler(prompt, padrao):
    suf = f" [{padrao}]" if padrao not in (None, "") else ""
    try:
        return input(f"  {prompt}{suf}: ").strip()
    except EOFError:
        raise RuntimeError("Sem terminal interativo para ler as respostas.")


def num(prompt, padrao=None, lo=None, hi=None, lo_incl=True, unidade="", vazio_ok=False):
    rot = prompt + (f" ({unidade})" if unidade else "")
    while True:
        t = _ler(rot, br(padrao, 4) if padrao is not None else ("vazio = automático" if vazio_ok else None))
        if t == "":
            if padrao is not None or vazio_ok:
                return padrao
            print("    ! Digite um valor.")
            continue
        # o padrão aparece como "15.000": nesses campos, digitar "15.000" também é quinze mil
        if ((padrao or 0) >= 1000 or prompt.startswith(("Módulo", "Resistência de ponta"))) and \
                re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t):
            t = t.replace(".", "")
        try:
            v = float(t.replace(",", "."))
        except ValueError:
            print("    ! Digite um número.")
            continue
        if lo is not None and (v < lo if lo_incl else v <= lo):
            print(f"    ! O valor deve ser {'>=' if lo_incl else '>'} {br(lo)}.")
            continue
        if hi is not None and v > hi:
            print(f"    ! O valor deve ser <= {br(hi)}.")
            continue
        return v


def inteiro(prompt, padrao, lo, hi):
    while True:
        t = _ler(prompt, str(padrao))
        try:
            v = padrao if t == "" else int(t)
        except ValueError:
            print("    ! Digite um inteiro.")
            continue
        if lo <= v <= hi:
            return v
        print(f"    ! Entre {lo} e {hi}.")


def texto(prompt, padrao):
    return _ler(prompt, padrao) or padrao


def sim(prompt, padrao=True):
    while True:
        t = _ler(prompt + " (s/n)", "s" if padrao else "n").lower()
        if t == "":
            return padrao
        if t in ("s", "sim", "y"):
            return True
        if t in ("n", "nao", "não", "no"):
            return False


def opcao(titulo, opcoes, padrao=1):
    print("\n  " + titulo)
    for i, o in enumerate(opcoes, 1):
        print(f"    {i}) {o}")
    return inteiro("Opção", padrao, 1, len(opcoes))


def secao(t):
    print("\n" + "-" * 72 + "\n" + t + "\n" + "-" * 72)


def perguntar(caso=None):
    """Pergunta tudo (padrões = caso dado ou exemplo). Devolve o caso."""
    c = copy.deepcopy(caso or E.padrao())
    print("=" * 72)
    print(" PLAXIS 3D - ESTACAS (embedded beam)")
    print(" Enter aceita o valor entre colchetes. Unidades: m, kN. z = 0 no terreno, negativo para baixo.")
    print("=" * 72)

    secao("0) ORIGEM DAS ESTACAS")
    o = opcao("De onde vêm as estacas?", [
        f"Manter as do caso ({len(c['estacas'])} estaca(s))",
        "JSON do app de locação (contrato v1, <projeto>_plaxis3d.json)",
        "Uma estaca isolada",
        "Grupo retangular nx × ny sob um bloco"], 1)
    if o == 2:
        while True:
            arq = texto("Caminho do JSON da locação", "").strip('"')
            if arq and os.path.exists(arq):
                break
            print("    ! Arquivo não encontrado.")
        c, av = E.de_locacao(arq, c)
        print(f"    {len(c['estacas'])} estaca(s) importada(s).")
        for a in av:
            print("    (aviso) " + a)
    elif o in (3, 4):
        D = num("Diâmetro D", 0.5, lo=0, lo_incl=False, unidade="m")
        L = num("Comprimento", 12.0, lo=0, lo_incl=False, unidade="m")
        zt = num("Cota do topo z (0 = terreno; negativo = abaixo)", 0.0, hi=0.0, unidade="m")
        if o == 3:
            F = num("Carga vertical no topo", 800.0, lo=0, unidade="kN")
            c["estacas"] = [{"nome": "E1", "x": 0.0, "y": 0.0, "z_topo": zt, "comprimento": L, "D": D,
                             "carga_kN": F, "grupo": ""}]
        else:
            nx = inteiro("Estacas em x (nx)", 2, 1, 20)
            ny = inteiro("Estacas em y (ny)", 2, 1, 20)
            s = num("Espaçamento entre eixos", round(3 * D, 2), lo=0, lo_incl=False, unidade="m")
            Ft = num("Carga total no bloco", 800.0 * nx * ny, lo=0, unidade="kN")
            c["estacas"] = []
            k = 1
            for j in range(ny):
                for i in range(nx):
                    c["estacas"].append({"nome": f"E{k}", "x": (i - (nx - 1) / 2) * s, "y": ((ny - 1) / 2 - j) * s,
                                         "z_topo": zt, "comprimento": L, "D": D, "carga_kN": Ft / (nx * ny), "grupo": "B1"})
                    k += 1
            c["blocos"]["criar"] = True

    secao("1) PROJETO")
    c["id"] = texto("Nome do caso (pasta de resultados)", c["id"])
    c["titulo"] = texto("Title do projeto no PLAXIS", c["titulo"])
    c["nivel_agua"] = num("Nível d'água z (negativo = abaixo do terreno)", c["nivel_agua"], unidade="m")

    secao("2) CAMADAS (Mohr-Coulomb, drenado; a última vai até o fundo do modelo)")
    if not sim(f"Manter as {len(c['camadas'])} camada(s) do caso?", True):
        n = inteiro("Quantas camadas?", len(c["camadas"]), 1, 10)
        novas = []
        for i in range(n):
            b = c["camadas"][min(i, len(c["camadas"]) - 1)]
            print(f"\n  --- Camada {i + 1} (de cima para baixo) ---")
            novas.append({
                "nome": texto("Nome", b["nome"] if i < len(c["camadas"]) else f"Camada {i + 1}"),
                "espessura": num("Espessura", b["espessura"], lo=0, lo_incl=False, unidade="m"),
                "gamma_unsat": num("γ acima do NA", b["gamma_unsat"], lo=0, unidade="kN/m³"),
                "gamma_sat": num("γ saturado", b["gamma_sat"], lo=0, unidade="kN/m³"),
                "E": num("Módulo de elasticidade E'", b["E"], lo=0, lo_incl=False, unidade="kN/m²"),
                "nu": num("Coeficiente de Poisson ν'", b["nu"], lo=0, hi=0.499),
                "c": num("Coesão c'", b["c"], lo=0, unidade="kN/m²"),
                "phi": num("Ângulo de atrito φ'", b["phi"], lo=0, hi=60, unidade="graus"),
                "psi": num("Ângulo de dilatância ψ", b["psi"], lo=0, hi=40, unidade="graus"),
                "qs": num("Atrito lateral unitário último q_s", b["qs"], lo=0, unidade="kPa"),
                "qb": num("Resistência de ponta unitária q_b (se a ponta ficar nesta camada)", b["qb"], lo=0, unidade="kPa"),
            })
        c["camadas"] = novas

    secao("3) ESTACA (embedded beam, seção circular maciça)")
    p = c["estaca"]
    e_inf = num("Módulo de elasticidade E da estaca (vazio = pela NBR 6118 com o fck)", p["E"], lo=0, lo_incl=False,
                unidade="kN/m²", vazio_ok=True)
    p["E"] = e_inf
    if not e_inf:
        p["fck"] = num("fck do concreto", p["fck"], lo=10, hi=50, unidade="MPa")
    p["gamma_concreto"] = num("Peso específico do concreto", p["gamma_concreto"], lo=0, unidade="kN/m³")
    p["gamma"] = num("γ do embedded beam (vazio = concreto − solo médio, como no tutorial da Bentley)", p["gamma"],
                     lo=0, unidade="kN/m³", vazio_ok=True)
    r = opcao("Resistência lateral e de ponta:", [
        "Pelas camadas: T = q_s·π·D por camada, ajustada a uma reta (Linear); F_max = q_b·π·D²/4",
        "Informar T_skin,start,max, T_skin,end,max e F_max (iguais para todas as estacas)"],
        1 if p["resistencia"] == "camadas" else 2)
    p["resistencia"] = "camadas" if r == 1 else "manual"
    if r == 2:
        p["TSkinStartMax"] = num("T_skin,start,max (topo)", p["TSkinStartMax"] or 50.0, lo=0, unidade="kN/m")
        p["TSkinEndMax"] = num("T_skin,end,max (ponta)", p["TSkinEndMax"] or 150.0, lo=0, unidade="kN/m")
        p["FMax"] = num("F_max (ponta)", p["FMax"] or 500.0, lo=0, unidade="kN")

    grupos = {e.get("grupo") for e in c["estacas"] if e.get("grupo")}
    if grupos:
        secao(f"4) BLOCOS ({len(grupos)} grupo(s) com estacas)")
        b = c["blocos"]
        b["criar"] = sim("Criar um bloco (placa) por grupo, no topo das estacas?", b["criar"])
        if b["criar"]:
            b["espessura"] = num("Espessura do bloco", b["espessura"], lo=0, lo_incl=False, unidade="m")
            b["folga"] = num("Folga do bloco além da face das estacas", b["folga"], lo=0, unidade="m")
            b["carga"] = "distribuida" if opcao("Carga do grupo:", [
                "Distribuída no bloco (surface load; receita validada na sapata)",
                "Concentrada no centro do bloco (point load) [não testado]"], 1 if b["carga"] == "distribuida" else 2) == 1 \
                else "pontual"

    secao("5) CARGA E MALHA")
    print("  As cargas de cada estaca vêm do caso (ou da locação); sem carga, usa a carga padrão.")
    c["carga"]["carga_padrao_kN"] = num("Carga padrão por estaca", c["carga"]["carga_padrao_kN"], lo=0, unidade="kN")
    c["carga"]["fator"] = num("Fator sobre as cargas (ex.: 2 para levar perto da ruptura)", c["carga"]["fator"],
                              lo=0, lo_incl=False)
    c["carga"]["passos"] = inteiro("Número mínimo de passos da fase Carga (pontos da curva)", c["carga"]["passos"], 1, 500)
    nomes = list(E.PRESETS_MALHA)
    atual = nomes.index(c["malha"].get("nome", "medium")) + 1 if c["malha"].get("nome") in nomes else 3
    c["malha"] = {"nome": nomes[opcao("Malha (preset do PLAXIS):", nomes, atual) - 1]}

    secao("6) DOMÍNIO")
    der = E.derivados(c)
    d = der["dominio"]
    print(f"  Domínio {d['fonte']}: x {br(d['xmin'])} a {br(d['xmax'])}, y {br(d['ymin'])} a {br(d['ymax'])}, "
          f"profundidade {br(d['profundidade'])} m")
    if not sim("Aceitar?", True):
        c["dominio"] = {
            "xmin": num("x mínimo", d["xmin"], unidade="m"), "xmax": num("x máximo", d["xmax"], unidade="m"),
            "ymin": num("y mínimo", d["ymin"], unidade="m"), "ymax": num("y máximo", d["ymax"], unidade="m"),
            "profundidade": num("Profundidade (fundo em z = −H)", d["profundidade"], lo=0, lo_incl=False, unidade="m")}
    return c
