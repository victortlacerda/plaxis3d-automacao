# -*- coding: utf-8 -*-
"""PLAXIS 3D - estacas: lê o Output do projeto calculado (aberto no Input) e grava CSV e gráficos.

    python resultados_estacas.py                       usa o caso mais recente em resultados/
    python resultados_estacas.py --pasta resultados\\<id>
Opções: --porta 10000, --senha X, --plaxis-python <site-packages>, --abrir (abre o .p3d do caso no Input antes)

Saídas na pasta do caso: estacas_curva.csv/.png (carga × recalque), estacas_N.csv/.png (N ao longo das estacas),
estacas_resumo.csv (N no topo e na ponta, atrito mobilizado, comparação com R_lateral + R_ponta) e extracao_log.json.
"""
import argparse
import glob
import json
import os
import sys
from pathlib import Path

AQUI = Path(globals().get("__file__", "resultados_estacas.py")).resolve().parent
sys.path.insert(0, str(AQUI))

from estacas3d import api  # noqa: E402
from estacas3d.extrair import Extrator  # noqa: E402


def main(argv=None, s_i=None, g_i=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta")
    ap.add_argument("--porta", type=int, default=10000)
    ap.add_argument("--senha")
    ap.add_argument("--plaxis-python")
    ap.add_argument("--abrir", action="store_true")
    a = ap.parse_args(argv)
    pasta = a.pasta
    if not pasta:
        cands = sorted(glob.glob(str(AQUI / "resultados" / "*" / "ultimo_modelo_estacas.json")), key=os.path.getmtime)
        if not cands:
            print("Nenhum caso em resultados/. Rode o programa_estacas.py antes.")
            return 2
        pasta = os.path.dirname(cands[-1])
    with open(os.path.join(pasta, "ultimo_modelo_estacas.json"), encoding="utf-8") as fh:
        info = json.load(fh)
    print(f"Caso: {info['id']}  ({pasta})")
    try:
        if g_i is None:
            api.garantir_plxscripting(a.plaxis_python)
        senha = api.ler_senha(a.senha)
        if g_i is None:
            s_i, g_i = api.conectar(a.porta, senha)
    except Exception as e:  # noqa: BLE001
        print(f"Não conectei ao PLAXIS 3D: {e}")
        return 3
    if a.abrir:
        api.tentar([], "abrir projeto", lambda: s_i.open(info["projeto"]))
    ex = Extrator(g_i, senha, info)
    arqs = ex.extrair(pasta)
    for k, v in arqs.items():
        print(f"  {k}: {v}")
    ruins = [x for x in ex.log if x.startswith("[ignorado]")]
    if ruins:
        print(f"{len(ruins)} leitura(s) falharam (veja extracao_log.json):")
        for x in ruins[:10]:
            print("  - " + x[:200])
    return 0


if __name__ == "__main__":
    _g = globals()
    if _g.get("g_i") is not None:
        sys.exit(main(sys.argv[1:] if len(sys.argv) > 1 else [], _g.get("s_i"), _g.get("g_i")))
    sys.exit(main())
