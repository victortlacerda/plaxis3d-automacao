# -*- coding: utf-8 -*-
"""Radier (placa sobre o solo, sem estacas) no PLAXIS 3D. Usa o código comum da pasta vizinha estacas/ (estacas3d)."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ESTACAS = RAIZ.parent / "estacas"

try:
    import estacas3d  # noqa: F401
except ImportError:
    if not (ESTACAS / "estacas3d" / "modelo.py").is_file():
        raise SystemExit(f"Falta a pasta {ESTACAS}: o modelador de radier usa o código comum que está em estacas3d. "
                         "Deixe as pastas radier e estacas lado a lado.") from None
    sys.path.append(str(ESTACAS))
