# -*- coding: utf-8 -*-
"""
dwg_para_dxf.py - converte DWG em DXF para abrir no app de locação.

Usa o ODA File Converter (gratuito, da Open Design Alliance) por meio do
complemento odafc do ezdxf: ezdxf.addons.odafc.convert(origem, destino, version=..., audit=..., replace=...).
O .dxf é gravado ao lado do .dwg, com o mesmo nome.

Requisitos (uma vez só):
  1. ODA File Converter instalado (https://www.opendesign.com/guestfiles/oda_file_converter);
  2. pip install ezdxf   (ou rode instalar_dependencias.bat).

Uso: python dwg_para_dxf.py planta.dwg [outra.dwg ...]  (ou arraste sobre dwg_para_dxf.bat)
"""
import os
import sys


def converter(caminho_dwg, versao="R2018"):
    from ezdxf.addons import odafc
    if not odafc.is_installed():
        raise RuntimeError("ODA File Converter não encontrado. Instale-o (gratuito) e rode de novo. "
                           "Se instalou em pasta diferente da padrão, configure 'win_exec_path' do ezdxf (veja o README).")
    destino = os.path.splitext(caminho_dwg)[0] + ".dxf"
    odafc.convert(caminho_dwg, destino, version=versao, audit=True, replace=True)
    return destino


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cod = 0
    for c in argv:
        try:
            if not c.lower().endswith(".dwg"):
                print("Ignorado (não é .dwg): " + c)
                continue
            print("Convertido: " + converter(c))
        except Exception as err:  # mostra o erro e segue para o próximo arquivo
            print("ERRO em {}: {}".format(c, err))
            cod = 1
    return cod


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
