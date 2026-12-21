# -*- coding: utf-8 -*-
"""Testes do leitor do contrato (sem PLAXIS)."""
import copy, json, os, sys
RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(RAIZ, "python"))
from locacao_plaxis3d import carregar, ler_dict, ContratoInvalido

loc = carregar(os.path.join(RAIZ, "exemplos", "exemplo_plaxis3d.json"))
assert len(loc.sapatas) == 3 and len(loc.estacas) == 6, (len(loc.sapatas), len(loc.estacas))
s2 = [s for s in loc.sapatas if s.nome == "S2"][0]
assert not s2.alinhada and abs(s2.B - 1.8) < 1e-9
e1 = [e for e in loc.estacas if e.nome == "E1"][0]
assert e1.ponta == (e1.x, e1.y, e1.z_topo - e1.comprimento)
assert not loc.avisos, loc.avisos

base = json.load(open(os.path.join(RAIZ, "exemplos", "exemplo_plaxis3d.json"), encoding="utf-8"))
ruim = copy.deepcopy(base); ruim["estacas"][0]["D"] = 0
try:
    ler_dict(ruim); raise AssertionError("deveria recusar D = 0")
except ContratoInvalido:
    pass
ruim = copy.deepcopy(base); ruim["versao"] = 9
try:
    ler_dict(ruim); raise AssertionError("deveria recusar versão 9")
except ContratoInvalido:
    pass
av = copy.deepcopy(base); av["sapatas"][0]["cantos"] = [[0, 0]] * 4
assert any("cantos" in a for a in ler_dict(av).avisos)
print("test_leitor: ok")
