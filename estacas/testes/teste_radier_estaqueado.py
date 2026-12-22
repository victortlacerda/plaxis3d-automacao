# -*- coding: utf-8 -*-
"""Contas do radier estaqueado (sem PLAXIS)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from estacas3d import radier_estaqueado as R  # noqa: E402
from estacas3d.entrada import ErroEntrada  # noqa: E402

falhas = []


def checar(cond, msg):
    print(("ok    " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def recusa(fn):
    try:
        fn()
    except ErroEntrada:
        return True
    return False


def est(nome, x, y, z=-1.0, L=12.0, D=0.5):
    return {"nome": nome, "x": x, "y": y, "z_topo": z, "comprimento": L, "D": D}


EL = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]          # em L, com canto reentrante em (4, 4)
r = {"nome": "R1", "contorno": EL, "z": -1.0}
checar(R.area_contorno(EL) == 64 and R.area_contorno(EL[::-1]) == 64, "área do contorno em L, nos dois sentidos")
checar(abs(R.distancia_borda(2, 7, EL) - 2) < 1e-9 and abs(R.distancia_borda(6, 6, EL) + 2) < 1e-9, "dentro e fora do L")
novas, por, av = R.associar([r], [est("E1", 2, 2), est("E2", 7, 7), est("E3", 9.9, 2), est("E4", 2, 8, z=-1.5)])
checar(por == {"R1": ["E1", "E3", "E4"]} and novas[1]["radier"] == "", "estaca no vão do L fica fora do radier")
checar(any("E3" in a and "borda" in a for a in av), "avisa a estaca que passa da borda")
checar(novas[3]["z_topo"] == -1 and novas[3]["comprimento"] == 12.5, "topo vai ao plano da placa e a ponta não muda")
checar(not any("E1" in a for a in av), "estaca certa não gera aviso")
checar(recusa(lambda: R.associar([r], [est("E1", 2, 2, z=-4)])), "cotas muito diferentes: recusa")
checar(recusa(lambda: R.associar([r, dict(r, nome="R2")], [est("E1", 2, 2)])), "estaca sob dois radiers: recusa")
d = R.divisao(9000.0, 1000.0, {"E1": 4000.0, "E2": 3000.0})
checar(d["alfa"] == 0.7 and d["contato_kN"] == 3000 and not R.conferir_divisao(d), "7000 de 10000 kN nas estacas: alfa 0,70")
checar(R.conferir_divisao(R.divisao(100.0, 0.0, {"E1": 150.0})) and R.divisao(0, 0, {})["alfa"] is None, "divisão que não fecha é avisada")
print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
