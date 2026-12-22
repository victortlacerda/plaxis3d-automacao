# -*- coding: utf-8 -*-
"""App de sapatas: locação, solo, cálculo no PLAXIS 3D e resultados na mesma tela do navegador.

    python app_sapatas.py [--porta 8790] [--sem-navegador] [--plaxis-python <site-packages do Python do PLAXIS>]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sapatas3d import servidor  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--porta", type=int, default=servidor.PORTA)
    ap.add_argument("--sem-navegador", action="store_true")
    ap.add_argument("--plaxis-python")
    a = ap.parse_args()
    servidor.servir(a.porta, not a.sem_navegador, a.plaxis_python)
