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
assert loc.solo is None and loc.avisos == ["o arquivo não traz o solo"], loc.avisos
cs = carregar(os.path.join(RAIZ, "exemplos", "exemplo_com_solo_plaxis3d.json"))
assert cs.solo["nivel_agua"] == -2.5 and cs.solo["camadas"][0]["E"] == 12000 and not cs.avisos, (cs.solo, cs.avisos)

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
cb = json.load(open(os.path.join(RAIZ, "exemplos", "exemplo_com_solo_plaxis3d.json"), encoding="utf-8"))
for campo, v in (("E", None), ("E", 0), ("nu", 0.5), ("phi", -1)):
    ruim = copy.deepcopy(cb); ruim["solo"]["camadas"][0][campo] = v
    try:
        ler_dict(ruim); raise AssertionError("deveria recusar {} = {}".format(campo, v))
    except ContratoInvalido:
        pass
print("test_leitor: ok")
