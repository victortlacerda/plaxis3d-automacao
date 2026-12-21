# -*- coding: utf-8 -*-
"""Ajudantes da API do PLAXIS 3D (plxscripting), no padrão dos repositórios cortina-atirantada e solo-grampeado.

- tentar(): tenta grafias alternativas de um comando e registra no log qual funcionou.
- definir(): setproperties primeiro (recusa nome errado); setattr só se o proxy confirmar (.value).
- opcional(): como tentar(), mas não interrompe (registra "[ignorado]").
- ativar(): acha o objeto pelo nome também nas coleções do modo Staged construction,
  onde o PLAXIS renomeia (ex.: EmbeddedBeam_1 -> EmbeddedBeam_1_1).
- conectar(): acha o plxscripting (também na pasta do Python do PLAXIS) e abre o servidor.
"""
from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path


class ErroPlaxis(RuntimeError):
    pass


def tentar(log, rotulo, *opcoes):
    erros = []
    for i, fn in enumerate(opcoes):
        try:
            r = fn()
            log.append(f"{rotulo}: ok" + (f" (opção {i + 1})" if i else ""))
            return r
        except Exception as e:  # noqa: BLE001 - a API levanta tipos variados
            msg = str(e).strip().splitlines()
            erros.append(f"{type(e).__name__}: {msg[-1] if msg else ''}")
    raise ErroPlaxis(f"{rotulo}: nenhuma opção funcionou -> " + " | ".join(erros))


def opcional(log, rotulo, *opcoes):
    try:
        return tentar(log, rotulo, *opcoes)
    except ErroPlaxis as e:
        log.append(f"[ignorado] {e}"[:600])
        return None


def definir(log, obj, nome, valor_, alternativas=()):
    """Uma propriedade por vez: setproperties com cada grafia; depois setattr confirmado pelo servidor."""
    nomes = (nome,) + tuple(alternativas)
    ops = [lambda n=n: obj.setproperties(n, valor_) for n in nomes]
    for n in nomes:
        def via_attr(n=n):
            setattr(obj, n, valor_)
            if not hasattr(getattr(obj, n), "value"):
                raise ErroPlaxis(f"{n}: atributo local, não chegou ao PLAXIS")
        ops.append(via_attr)
    return tentar(log, f"{nome_de(obj)}.{nome} = {valor_!r}", *ops)


def valor(x):
    return getattr(x, "value", x)


def nome_de(obj):
    try:
        return str(valor(obj.Name))
    except Exception:  # noqa: BLE001
        return str(obj)


def lista(res):
    return list(res) if isinstance(res, (list, tuple)) else [res]


def achar(res, chave):
    """Dos objetos devolvidos por um comando, o primeiro cujo nome contém `chave`."""
    itens = lista(res)
    for it in itens:
        if chave.lower() in nome_de(it).lower():
            return it
    raise ErroPlaxis(f"nenhum objeto com '{chave}' em {[nome_de(i) for i in itens]}")


COLECOES = ("EmbeddedBeams", "Plates", "PointLoads", "SurfaceLoads", "Soils", "Beams")


def _parentes(g, nome):
    achados = []
    for col in COLECOES:
        try:
            for it in getattr(g, col):
                n = nome_de(it)
                if n == nome or n.startswith(nome + "_"):
                    achados.append(it)
        except Exception:  # noqa: BLE001
            continue
    return achados


def ativar(log, g, obj, fase, rotulo=None):
    nome = nome_de(obj)

    def por_colecao():
        filhos = _parentes(g, nome)
        if not filhos:
            raise ErroPlaxis(f"{nome}: nada nas coleções")
        for f in filhos:
            g.activate(f, fase)
        return filhos
    return tentar(log, f"activate {rotulo or nome}",
                  lambda: g.activate(obj, fase),
                  lambda: g.activate(getattr(g, nome), fase),
                  por_colecao)


# ---------------------------------------------------------------------- conexão
PASTA = Path(__file__).resolve().parents[1]

# Onde o PLAXIS costuma instalar o Python com o plxscripting (confira no seu computador; a variável
# PLAXIS_PYTHON ou o argumento --plaxis-python têm prioridade).
PASTAS_PLXSCRIPTING = (
    r"C:\ProgramData\Seequent\PLAXIS Python Distribution V3\python\Lib\site-packages",
    r"C:\ProgramData\Seequent\PLAXIS Python Distribution V2\python\Lib\site-packages",
    r"C:\ProgramData\Bentley\Geotechnical\PLAXIS Python Distribution V2\python\Lib\site-packages",
    r"C:\ProgramData\Bentley\Geotechnical\PLAXIS Python Distribution V1\python\Lib\site-packages",
)


def garantir_plxscripting(pasta_extra=None):
    try:
        import plxscripting  # noqa: F401
        return None
    except ImportError:
        pass
    for p in [pasta_extra, os.environ.get("PLAXIS_PYTHON")] + list(PASTAS_PLXSCRIPTING):
        if p and Path(p).exists() and p not in sys.path:
            sys.path.append(p)
            try:
                import plxscripting  # noqa: F401
                return p
            except ImportError:
                sys.path.remove(p)
    raise ErroPlaxis("Não achei o plxscripting. Informe a pasta site-packages do Python do PLAXIS em "
                     "--plaxis-python ou na variável PLAXIS_PYTHON.")


def ler_senha(arg=None):
    """Senha do servidor de scripts do PLAXIS 3D (é outra, diferente da do 2D).
    Ordem: argumento (senha ou caminho de .txt), PLAXIS_PASSWORD, windows/senha_plaxis3d.txt, pergunta."""
    if arg:
        p = Path(arg)
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
        if not arg.lower().endswith(".txt"):
            return arg
    if os.environ.get("PLAXIS_PASSWORD"):
        return os.environ["PLAXIS_PASSWORD"]
    for p in (PASTA / "windows" / "senha_plaxis3d.txt", PASTA / "senha_plaxis3d.txt"):
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    return getpass.getpass("Senha do servidor de scripts do PLAXIS 3D Input: ")


def conectar(porta=10000, senha=None, host="localhost"):
    from plxscripting.easy import new_server
    return new_server(host, porta, password=senha)
