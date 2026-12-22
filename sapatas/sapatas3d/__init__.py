# -*- coding: utf-8 -*-
"""Sapatas no PLAXIS 3D. Usa a API, o solo e o servidor local do modelador de estacas (pasta vizinha ../estacas),
tanto no repositório quanto em C:\\Users\\User, em vez de copiar o código."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
_VIZINHA = RAIZ.parent / "estacas"
if not (_VIZINHA / "estacas3d").is_dir():
    raise ImportError(f"não achei o modelador de estacas em {_VIZINHA}; as pastas estacas e sapatas precisam ficar "
                      "lado a lado.")
if str(_VIZINHA) not in sys.path:
    sys.path.append(str(_VIZINHA))
