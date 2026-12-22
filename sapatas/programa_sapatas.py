# -*- coding: utf-8 -*-
"""PLAXIS 3D - sapatas, sem a tela: monta, calcula e lê os resultados de um arquivo.

    python programa_sapatas.py obra_plaxis3d.json      JSON do app de locação ou um caso.json salvo
Opções: --so-conferir (não abre o PLAXIS), --so-montar (não calcula), --porta 10000, --senha X (ou arquivo .txt),
        --plaxis-python <site-packages do Python do PLAXIS>, --pasta <pasta de resultados>
"""
import argparse
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from sapatas3d import entrada as E  # noqa: E402
from sapatas3d.servidor import executar  # noqa: E402
from estacas3d import api  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo")
    ap.add_argument("--so-conferir", action="store_true")
    ap.add_argument("--so-montar", action="store_true")
    ap.add_argument("--porta", type=int, default=10000)
    ap.add_argument("--senha")
    ap.add_argument("--plaxis-python")
    ap.add_argument("--pasta", default=str(AQUI / "resultados"))
    a = ap.parse_args(argv)
    try:
        caso, av = E.ler(a.arquivo)
        der = E.derivados(caso)
    except (OSError, ValueError, KeyError) as e:      # inclui JSON e contrato inválidos
        print(f"ERRO nos dados: {e}")
        return 2
    print(E.resumo(caso, der))
    for x in av:
        print("  - " + x)
    if a.so_conferir:
        return 0
    base, n = caso["id"], 2
    while (Path(a.pasta) / caso["id"]).exists():      # não apaga rodada anterior
        caso["id"], n = f"{base}_{n}", n + 1
    try:
        api.garantir_plxscripting(a.plaxis_python)
        senha = api.ler_senha(a.senha)
        s_i, g_i = api.conectar(a.porta, senha)
    except Exception as e:  # noqa: BLE001
        print(f"\nNão conectei ao PLAXIS 3D: {e}\nConfira: Input aberto, servidor de scripts ativo e a senha do 3D.")
        return 3
    pasta = Path(a.pasta) / caso["id"]
    r = executar(s_i, g_i, caso, der, av + der["avisos"], pasta, senha, not a.so_montar)
    print("\n" + ("FALHOU: " + str(r["erro"]) if r["erro"] else "OK"))
    if r["parou"]:
        print(f"A fase Carga parou antes de {E.br(caso['modelo']['fator_carga'])} × a carga de serviço"
              + (f": chegou a {E.br(r['fator_atingido'])} ×." if r.get("fator_atingido") else "."))
    for s in r.get("resumo") or []:
        print(f"  {s['sapata']:<10} {E.br(s['carga_kN'], 0):>8} kN   recalque {E.br(s['recalque_mm'], 1)} mm")
    for x in r["avisos"][len(av) + len(der["avisos"]):]:
        print("(aviso) " + x)
    print(f"Pasta: {pasta}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
