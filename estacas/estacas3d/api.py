# -*- coding: utf-8 -*-
"""Ajudantes da API do PLAXIS 3D (plxscripting), no padrão dos repositórios cortina-atirantada e solo-grampeado.

- tentar(): tenta grafias alternativas de um comando e registra no log qual funcionou.
- definir(): setproperties primeiro (recusa nome errado); setattr só se o proxy confirmar (.value).
- opcional(): como tentar(), mas não interrompe (registra "[ignorado]").
- ativar(): acha o objeto pelo nome também nas coleções do modo Staged construction,
  onde o PLAXIS renomeia (ex.: EmbeddedBeam_1 -> EmbeddedBeam_1_1).
- garantir_plxscripting(): acha o plxscripting, também na pasta do Python do PLAXIS.
- conectar(): abre o servidor, só depois de exigir_plaxis3d() confirmar que quem atende na porta é o PLAXIS 3D.
"""
from __future__ import annotations

import getpass
import os
import re
import sys
import time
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


ESPERA_OUTPUT = 20.0       # s
_FAMILIAS = ((2, 24, 8, 20), (23, 56, 20, 52))      # AF, bytes por linha, posição da porta e do PID (IPv4 e IPv6)


def _pids_da_tabela(dados, familia, porta):
    """PIDs que escutam em `porta`, na tabela MIB_TCPTABLE_OWNER_PID / MIB_TCP6TABLE_OWNER_PID do Windows."""
    _, tam, pos_porta, pos_pid = next(f for f in _FAMILIAS if f[0] == familia)
    n = int.from_bytes(dados[:4], "little")
    linhas = (dados[4 + k * tam:4 + (k + 1) * tam] for k in range(n))
    return {int.from_bytes(li[pos_pid:pos_pid + 4], "little") for li in linhas
            if int.from_bytes(li[pos_porta:pos_porta + 2], "big") == porta}


def donos_da_porta(porta):
    """Executáveis (caminho completo) que escutam na porta TCP deste computador, em IPv4 e IPv6.

    Lista vazia: ninguém escuta. None: não deu para consultar (fora do Windows ou erro do sistema).
    Um processo que o Windows não deixa identificar entra como "?". Só lê; não se conecta a nada."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes as w
    ip, k32 = ctypes.WinDLL("iphlpapi"), ctypes.WinDLL("kernel32", use_last_error=True)
    tabela = ip.GetExtendedTcpTable
    tabela.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.DWORD), w.BOOL, w.ULONG, ctypes.c_int, w.ULONG]
    tabela.restype = w.DWORD
    k32.OpenProcess.argtypes, k32.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
    k32.CloseHandle.argtypes = [w.HANDLE]
    k32.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    pids = set()
    for familia, *_ in _FAMILIAS:
        tam = w.DWORD(0)
        tabela(None, ctypes.byref(tam), False, familia, 3, 0)            # 3 = TCP_TABLE_OWNER_PID_LISTENER
        for _tentativa in range(5):                                      # a tabela pode crescer entre as chamadas
            buf = ctypes.create_string_buffer(max(tam.value, 4))
            tam.value = len(buf)
            erro = tabela(buf, ctypes.byref(tam), False, familia, 3, 0)
            if erro != 122:                                              # ERROR_INSUFFICIENT_BUFFER
                break
        if erro:
            return None
        pids |= _pids_da_tabela(buf.raw, familia, porta)
    donos = []
    for pid in sorted(pids):
        nome = "?"
        h = k32.OpenProcess(0x1000, False, pid)                          # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            txt, n = ctypes.create_unicode_buffer(32768), w.DWORD(32768)
            if k32.QueryFullProcessImageNameW(h, 0, txt, ctypes.byref(n)):
                nome = txt.value
            k32.CloseHandle(h)
        donos.append(nome)
    return donos


def exigir_plaxis3d(porta, host="localhost", papel="Input"):
    """Recusa a porta se quem atende não for o PLAXIS 3D (papel: "Input" ou "Output").

    Chame antes de new_server(): assim nem a senha chega ao programa errado. O PLAXIS 2D usa a mesma porta padrão, e
    um new() nele fecharia o projeto aberto. Na dúvida, recusa. Nomes dos executáveis: plxscripting/const.py."""
    porta = int(valor(porta))
    dica = ("Nada foi enviado a esse programa. No PLAXIS 3D, veja a porta em Expert > Configure remote scripting server "
            "e informe a mesma aqui.")
    if host not in ("localhost", "127.0.0.1", "::1"):
        raise ErroPlaxis(f"o PLAXIS 3D precisa estar neste computador: em {host} não dá para conferir que programa atende.")
    donos = donos_da_porta(porta)
    limite = time.monotonic() + ESPERA_OUTPUT
    while donos == [] and papel != "Input" and time.monotonic() < limite:      # o Output pode ainda estar abrindo
        time.sleep(0.5)
        donos = donos_da_porta(porta)
    if donos is None:
        raise ErroPlaxis(f"não consegui conferir que programa atende na porta {porta}, então não me conectei. {dica}")
    if not donos:
        raise ErroPlaxis(f"nenhum programa atende na porta {porta}. Confira se o PLAXIS 3D {papel} está aberto com o "
                         "servidor de scripts ativo.")
    for d in donos:
        exe = d.replace("/", "\\").rsplit("\\", 1)[-1]
        if not re.fullmatch(r"plaxis3d.*\.exe", exe, re.I) or (papel == "Input" and "output" in exe.lower()):
            quem = "um programa que não consegui identificar" if d == "?" else exe
            raise ErroPlaxis(f"na porta {porta} atende {quem}, e não o PLAXIS 3D {papel}. {dica}")


def conectar(porta=10000, senha=None, host="localhost", papel="Input"):
    """Abre o servidor de scripts do PLAXIS 3D, conferido antes (pelo processo) e depois (pelo nome que ele informa)."""
    exigir_plaxis3d(porta, host, papel)
    from plxscripting.easy import new_server
    s, g = new_server(host, int(valor(porta)), password=senha)
    nome = str(getattr(s, "server_full_name", None) or "")
    if "PLAXIS 2D" in nome.upper():
        raise ErroPlaxis(f"o servidor da porta {porta} é o {nome}, e não o PLAXIS 3D. Nenhum comando foi enviado.")
    return s, g
