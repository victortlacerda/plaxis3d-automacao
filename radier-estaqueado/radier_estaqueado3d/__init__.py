# -*- coding: utf-8 -*-
"""Radier estaqueado no PLAXIS 3D. Reaproveita o modelador de estacas da pasta vizinha (../estacas), tanto no
repositório quanto em C:\\Users\\User, em vez de copiar o código."""
import sys
from pathlib import Path

_VIZINHA = Path(__file__).resolve().parents[2] / "estacas"
if not (_VIZINHA / "estacas3d").is_dir():
    raise ImportError(f"não achei o modelador de estacas em {_VIZINHA}; as pastas estacas e radier-estaqueado precisam "
                      "ficar lado a lado.")
if str(_VIZINHA) not in sys.path:
    sys.path.append(str(_VIZINHA))
