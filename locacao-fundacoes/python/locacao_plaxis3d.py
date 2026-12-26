# -*- coding: utf-8 -*-
"""
locacao_plaxis3d.py - leitor do contrato v1 do app "Locação de Fundações -> PLAXIS 3D".

É a ponte entre o app web (index.html) e o app de modelagem no PLAXIS 3D:
  1. o app web gera  <projeto>_plaxis3d.json  (contrato v1);
  2. este módulo lê, valida e devolve listas de Sapata e Estaca em coordenadas LOCAIS;
  3. o app de modelagem (plaxis3d-automacao) recebe essas listas e cria o modelo.

NÃO conversa com o PLAXIS: não importa plxscripting nem usa g_i/s_i.
A integração com o modelador fica para depois, quando o modelador estiver pronto.

Uso em linha de comando (ou arrastando o JSON sobre resumo_locacao.bat):
    python locacao_plaxis3d.py arquivo_plaxis3d.json

Uso como módulo:
    from locacao_plaxis3d import carregar
    loc = carregar("obra_plaxis3d.json")
    for s in loc.sapatas: print(s.nome, s.x, s.y, s.cz, s.L, s.W, s.d, s.cantos)
    for e in loc.estacas: print(e.nome, e.topo, e.ponta, e.D)

Convenções (iguais às do plaxis3d-automacao/sapata):
  - unidades: m, kN, graus;
  - z = 0 na superfície do terreno, negativo para baixo (profundidade = -z);
  - sapata: (x, y) = centro, cz = z do plano, L em x e W em y antes da rotação,
    rot_graus anti-horário a partir de x, cantos já rotacionados;
  - estaca: vertical, topo (x, y, z_topo) e ponta (x, y, z_ponta = z_topo - comprimento).
"""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

FORMATO = "locacao-fundacoes-plaxis3d"
VERSOES_ACEITAS = (1,)


class ContratoInvalido(ValueError):
    """O JSON não segue o contrato (erro que impede o uso)."""


@dataclass
class Sapata:
    nome: str
    x: float
    y: float
    cz: float
    L: float
    W: float
    d: float
    rot_graus: float = 0.0
    cantos: List[Tuple[float, float]] = field(default_factory=list)
    x_global: Optional[float] = None
    y_global: Optional[float] = None
    carga_kN: float = 0.0
    grupo: str = ""

    @property
    def B(self) -> float:
        """Menor lado (largura B usada nos critérios de capacidade de carga)."""
        return min(self.L, self.W)

    @property
    def area(self) -> float:
        return self.L * self.W

    @property
    def alinhada(self) -> bool:
        """True se não há rotação (pode usar o mesmo caminho validado da sapata isolada)."""
        return abs(self.rot_graus) < 1e-9


@dataclass
class Estaca:
    nome: str
    x: float
    y: float
    z_topo: float
    comprimento: float
    D: float
    x_global: Optional[float] = None
    y_global: Optional[float] = None
    carga_kN: float = 0.0
    grupo: str = ""

    @property
    def z_ponta(self) -> float:
        return self.z_topo - self.comprimento

    @property
    def topo(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z_topo)

    @property
    def ponta(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z_ponta)


@dataclass
class Dominio:
    xmin: float
    xmax: float
    ymin: float
    ymax: float
    profundidade: float
    folga_lateral: Optional[float] = None


@dataclass
class Locacao:
    nome: str
    origem_global: Tuple[float, float]
    sapatas: List[Sapata]
    estacas: List[Estaca]
    dominio_sugerido: Optional[Dominio]
    avisos: List[str] = field(default_factory=list)
    caminho: str = ""
    solo: Optional[dict] = None             # {"nivel_agua": z, "camadas": [...]}; None = não informado
    modelo_estacas: dict = field(default_factory=dict)

    @property
    def elementos(self):
        return list(self.sapatas) + list(self.estacas)


# ---------------------------------------------------------------------------
def _f(obj, chave, onde, obrigatorio=True, padrao=None):
    v = obj.get(chave, padrao)
    if v is None:
        if obrigatorio:
            raise ContratoInvalido("{}: falta o campo '{}'".format(onde, chave))
        return padrao
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ContratoInvalido("{}: '{}' não é número ({!r})".format(onde, chave, v))
    if not math.isfinite(v):
        raise ContratoInvalido("{}: '{}' não é finito".format(onde, chave))
    return v


def _cantos(x, y, L, W, rot):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return [(x + u * c - v * s, y + u * s + v * c)
            for u, v in ((-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2))]


# Modelos constitutivos aceitos por camada: nome no PLAXIS, número do SoilModel e parâmetros, na ordem da tela.
# Números e nomes dos atributos confirmados no PLAXIS 3D 2024.2 (soiltest/docs/referencia-soiltest.md).
MODELOS_SOLO = {
    "MC": {"nome": "Mohr-Coulomb", "numero": 2, "campos": ("E", "nu", "c", "phi", "psi")},
    "HS": {"nome": "Hardening Soil", "numero": 3,
           "campos": ("E50", "Eoed", "Eur", "m", "nu_ur", "pref", "c", "phi", "psi", "OCR")},
    "HSsmall": {"nome": "HS small", "numero": 4,
                "campos": ("E50", "Eoed", "Eur", "m", "nu_ur", "pref", "c", "phi", "psi", "G0", "gamma07", "OCR")},
    "SS": {"nome": "Soft Soil", "numero": 5,
           "campos": ("lambda_mod", "kappa_mod", "nu_ur", "c", "phi", "psi", "OCR")},
    "MCC": {"nome": "Modified Cam-Clay", "numero": 8,
            "campos": ("lambda", "kappa", "M", "nu_ur", "e_init", "phi_inter", "OCR")},
    "LE": {"nome": "Linear Elastic", "numero": 1, "campos": ("E", "nu")},
}
DRENAGENS = {"D": "Drained", "UA": "Undrained A"}
CAMPOS_GERAIS = ("espessura", "gamma_unsat", "gamma_sat", "qs", "qb")
_POSITIVOS = ("espessura", "E", "E50", "Eoed", "Eur", "pref", "G0", "gamma07", "lambda_mod", "kappa_mod", "lambda",
              "kappa", "M", "e_init", "phi_inter")


def problemas_camada(c, exige_estaca=True):
    """Lista de erros de uma camada (vazia = ok). Confere modelo, campos faltando, faixas e relações entre parâmetros."""
    mod = c.get("modelo") or "MC"
    if mod not in MODELOS_SOLO:
        return ["modelo constitutivo desconhecido: {}".format(mod)]
    P = []
    if (c.get("drenagem") or "D") not in DRENAGENS:
        P.append("drenagem desconhecida: {}".format(c.get("drenagem")))
    v = {}
    for k in CAMPOS_GERAIS + MODELOS_SOLO[mod]["campos"]:
        x = c.get(k)
        if x is None:
            if exige_estaca or k not in ("qs", "qb"):
                P.append("falta {}".format(k))
            continue
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            P.append("{} não é número".format(k))
            continue
        v[k] = x
        if k in _POSITIVOS and x <= 0:
            P.append("{} precisa ser > 0".format(k))
        elif x < 0:
            P.append("{} não pode ser negativo".format(k))
        if k in ("nu", "nu_ur") and x >= 0.5:
            P.append("{} precisa ser < 0,5".format(k))
        if k in ("phi", "phi_inter") and x > 60:
            P.append("{} acima de 60 graus".format(k))
        if k == "m" and x > 1:
            P.append("m precisa ficar entre 0 e 1")
        if k == "OCR" and x < 1:
            P.append("OCR precisa ser >= 1")
    if mod in ("SS",) and v.get("lambda_mod", 1) <= v.get("kappa_mod", 0):
        P.append("lambda* precisa ser maior que kappa*")
    if mod == "MCC" and v.get("lambda", 1) <= v.get("kappa", 0):
        P.append("lambda precisa ser maior que kappa")
    if mod in ("HS", "HSsmall") and "Eur" in v and "E50" in v and v["Eur"] <= v["E50"]:
        P.append("Eur precisa ser maior que E50")
    if mod == "HSsmall" and all(k in v for k in ("G0", "Eur", "nu_ur")) and v["G0"] <= v["Eur"] / (2 * (1 + v["nu_ur"])):
        P.append("G0 precisa ser maior que Gur = Eur / (2 (1 + nu_ur)) = {:.0f} kPa".format(v["Eur"] / (2 * (1 + v["nu_ur"]))))
    return P


def _solo(obj):
    """Campo opcional 'solo'. Ausente ou sem camadas -> None. qs e qb podem faltar (só servem para estacas).
    Camada sem 'modelo' é Mohr-Coulomb; sem 'drenagem' é drenada (arquivos antigos continuam valendo)."""
    if not obj or not obj.get("camadas"):
        return None
    camadas = []
    for i, c in enumerate(obj["camadas"]):
        nome = str(c.get("nome") or "Camada {}".format(i + 1))
        P = problemas_camada(c, exige_estaca=False)
        if P:
            raise ContratoInvalido("solo, {}: {}".format(nome, "; ".join(P)))
        mod = c.get("modelo") or "MC"
        nova = {"nome": nome, "modelo": mod, "drenagem": c.get("drenagem") or "D"}
        for k in CAMPOS_GERAIS + MODELOS_SOLO[mod]["campos"]:
            nova[k] = c.get(k)
        camadas.append(nova)
    return {"nivel_agua": _f(obj, "nivel_agua", "solo"), "camadas": camadas}


def ler_dict(dados: dict, caminho: str = "") -> Locacao:
    """Converte o dicionário do contrato em Locacao. Erros graves levantam ContratoInvalido."""
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO:
        raise ContratoInvalido("o arquivo não é um contrato '{}'".format(FORMATO))
    versao = dados.get("versao")
    if versao not in VERSOES_ACEITAS:
        raise ContratoInvalido("versão {} não suportada (aceitas: {})".format(versao, VERSOES_ACEITAS))
    un = dados.get("unidades", {})
    if un.get("comprimento", "m") != "m" or un.get("forca", "kN") != "kN":
        raise ContratoInvalido("unidades esperadas m e kN, recebidas {}".format(un))

    og = dados.get("origem_global") or {}
    origem = (float(og.get("x", 0.0)), float(og.get("y", 0.0)))
    avisos: List[str] = []

    sapatas = []
    for i, s in enumerate(dados.get("sapatas", []) or []):
        onde = "sapata {} ({})".format(i + 1, s.get("nome", "?"))
        x, y = _f(s, "x", onde), _f(s, "y", onde)
        L, W, d = _f(s, "L", onde), _f(s, "W", onde), _f(s, "d", onde)
        cz = _f(s, "cz", onde)
        rot = _f(s, "rot_graus", onde, obrigatorio=False, padrao=0.0)
        if L <= 0 or W <= 0 or d <= 0:
            raise ContratoInvalido("{}: L, W e d precisam ser > 0".format(onde))
        cantos = [tuple(map(float, c)) for c in (s.get("cantos") or [])]
        calc = _cantos(x, y, L, W, rot)
        if len(cantos) != 4:
            cantos = calc
        elif max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(cantos, calc)) > 1e-3:
            avisos.append("{}: cantos do arquivo diferem dos calculados por x, y, L, W e rot; usei os calculados".format(onde))
            cantos = calc
        if cz > 0:
            avisos.append("{}: plano acima do terreno (cz = {})".format(onde, cz))
        sapatas.append(Sapata(nome=str(s.get("nome") or "S{}".format(i + 1)), x=x, y=y, cz=cz, L=L, W=W, d=d,
                              rot_graus=rot, cantos=cantos, x_global=s.get("x_global"), y_global=s.get("y_global"),
                              carga_kN=_f(s, "carga_kN", onde, False, 0.0), grupo=str(s.get("grupo") or "")))

    estacas = []
    for i, e in enumerate(dados.get("estacas", []) or []):
        onde = "estaca {} ({})".format(i + 1, e.get("nome", "?"))
        x, y = _f(e, "x", onde), _f(e, "y", onde)
        zt, comp, D = _f(e, "z_topo", onde), _f(e, "comprimento", onde), _f(e, "D", onde)
        if comp <= 0 or D <= 0:
            raise ContratoInvalido("{}: comprimento e D precisam ser > 0".format(onde))
        zp = e.get("z_ponta")
        if zp is not None and abs(float(zp) - (zt - comp)) > 1e-3:
            avisos.append("{}: z_ponta do arquivo difere de z_topo - comprimento; usei z_topo - comprimento".format(onde))
        if zt > 0:
            avisos.append("{}: topo acima do terreno (z_topo = {})".format(onde, zt))
        estacas.append(Estaca(nome=str(e.get("nome") or "E{}".format(i + 1)), x=x, y=y, z_topo=zt, comprimento=comp, D=D,
                              x_global=e.get("x_global"), y_global=e.get("y_global"),
                              carga_kN=_f(e, "carga_kN", onde, False, 0.0), grupo=str(e.get("grupo") or "")))

    dom = None
    ds = dados.get("dominio_sugerido")
    if ds:
        dom = Dominio(xmin=float(ds["xmin"]), xmax=float(ds["xmax"]), ymin=float(ds["ymin"]), ymax=float(ds["ymax"]),
                      profundidade=float(ds["profundidade"]), folga_lateral=ds.get("folga_lateral"))

    nomes = [el.nome for el in sapatas + estacas]
    rep = sorted({n for n in nomes if nomes.count(n) > 1})
    if rep:
        avisos.append("nomes repetidos: {}".format(", ".join(rep)))

    solo = _solo(dados.get("solo"))
    if solo is None:
        avisos.append("o arquivo não traz o solo")

    return Locacao(solo=solo, modelo_estacas=dict(dados.get("modelo_estacas") or {}), nome=(dados.get("projeto") or {}).get("nome", ""), origem_global=origem, sapatas=sapatas,
                   estacas=estacas, dominio_sugerido=dom, avisos=avisos, caminho=caminho)


def carregar(caminho: str) -> Locacao:
    with open(caminho, "r", encoding="utf-8-sig") as fh:
        dados = json.load(fh)
    return ler_dict(dados, caminho=os.path.abspath(caminho))


# ---------------------------------------------------------------------------
def _fmt(v, n=3):
    s = "{:.{}f}".format(v, n).rstrip("0").rstrip(".")
    return (s if s not in ("-0", "") else "0").replace(".", ",")


def resumo(loc: Locacao) -> str:
    L = []
    L.append("Locação: {}  ({})".format(loc.nome or "-", os.path.basename(loc.caminho) or "-"))
    L.append("Origem global (x0; y0): {} ; {} m".format(_fmt(loc.origem_global[0]), _fmt(loc.origem_global[1])))
    L.append("{} sapatas, {} estacas".format(len(loc.sapatas), len(loc.estacas)))
    if loc.dominio_sugerido:
        d = loc.dominio_sugerido
        L.append("Domínio sugerido (local): x {} a {}, y {} a {}, profundidade {} m".format(
            _fmt(d.xmin, 2), _fmt(d.xmax, 2), _fmt(d.ymin, 2), _fmt(d.ymax, 2), _fmt(d.profundidade, 2)))
    if loc.sapatas:
        L.append("")
        L.append("{:<10}{:>10}{:>10}{:>8}{:>7}{:>7}{:>7}{:>7}{:>10}  {}".format("Sapata", "x", "y", "cz", "L", "W", "d", "rot", "carga kN", "grupo"))
        for s in loc.sapatas:
            L.append("{:<10}{:>10}{:>10}{:>8}{:>7}{:>7}{:>7}{:>7}{:>10}  {}".format(
                s.nome[:9], _fmt(s.x), _fmt(s.y), _fmt(s.cz), _fmt(s.L), _fmt(s.W), _fmt(s.d), _fmt(s.rot_graus, 1), _fmt(s.carga_kN, 1), s.grupo))
    if loc.estacas:
        L.append("")
        L.append("{:<10}{:>10}{:>10}{:>8}{:>8}{:>7}{:>7}{:>10}  {}".format("Estaca", "x", "y", "z topo", "z ponta", "comp", "D", "carga kN", "grupo"))
        for e in loc.estacas:
            L.append("{:<10}{:>10}{:>10}{:>8}{:>8}{:>7}{:>7}{:>10}  {}".format(
                e.nome[:9], _fmt(e.x), _fmt(e.y), _fmt(e.z_topo), _fmt(e.z_ponta), _fmt(e.comprimento), _fmt(e.D), _fmt(e.carga_kN, 1), e.grupo))
    if loc.solo:
        L.append("")
        L.append("Solo: nível d'água em z = {} m".format(_fmt(loc.solo["nivel_agua"])))
        for c in loc.solo["camadas"]:
            L.append("  {} ({}, {}): ".format(c["nome"], MODELOS_SOLO[c["modelo"]]["nome"], DRENAGENS[c["drenagem"]]) + ", ".join(
                "{} {}".format(k, _fmt(c[k], 6) if c[k] is not None else "-")
                for k in CAMPOS_GERAIS + MODELOS_SOLO[c["modelo"]]["campos"]))
    L.append("")
    if loc.avisos:
        L.append("Avisos:")
        L.extend("  - " + a for a in loc.avisos)
    else:
        L.append("Sem avisos.")
    return "\n".join(L)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print("Uso: python locacao_plaxis3d.py arquivo_plaxis3d.json")
        print("(ou arraste o .json sobre resumo_locacao.bat)")
        return 2
    cod = 0
    for caminho in argv:
        try:
            print(resumo(carregar(caminho)))
        except (OSError, json.JSONDecodeError, ContratoInvalido) as err:
            print("ERRO em {}: {}".format(caminho, err))
            cod = 1
        print("-" * 78)
    return cod


if __name__ == "__main__":
    sys.exit(main())
