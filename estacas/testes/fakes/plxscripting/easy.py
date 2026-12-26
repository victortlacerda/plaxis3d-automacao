# -*- coding: utf-8 -*-
"""plxscripting falso para o PLAXIS 3D: aceita os comandos usados em estacas3d/ e grava cada um em LOG.
Os números do Output são inventados (curva hiperbólica e N decrescendo com a profundidade): só testa o fluxo,
não valida grafias da API real. Para simular uma grafia recusada, ponha o nome em RECUSAR."""
import math

LOG = []
RECUSAR = set()       # ex.: {"embeddedbeammat*"} recusa a forma de um comando só (tutorial) e força o caminho longo


class Valor:
    def __init__(self, v):
        self.value = v

    def __float__(self):
        return float(self.value)

    def __str__(self):
        return str(self.value)


class Obj:
    def __init__(self, nome, **kw):
        self.__dict__["_p"] = {"Name": Valor(nome)}
        self.__dict__["_p"].update(kw)

    def __getattr__(self, k):
        p = self.__dict__["_p"]
        if k in p:
            return p[k]
        raise AttributeError(f"{p['Name']}: propriedade {k} inexistente")

    def __setattr__(self, k, v):
        LOG.append(("set", str(self._p["Name"]), k, _r(v)))
        self._p[k] = Valor(v) if not isinstance(v, (Obj, Valor)) else v

    def setproperties(self, *a):
        if len(a) % 2:
            raise TypeError("pares nome/valor")
        for k, v in zip(a[::2], a[1::2]):
            self.__setattr__(k, v)

    def echo(self):
        return ", ".join(sorted(self._p))

    def __repr__(self):
        return str(self._p["Name"])


def _r(v):
    return str(v) if isinstance(v, (Obj,)) else v


class Phase(Obj):
    def __init__(self, nome):
        super().__init__(nome, Identification=Valor(nome), Deform=Obj(nome + ".Deform"), LogInfo=Valor(0))


class Colecao(list):
    def __init__(self, nome):
        super().__init__()
        self.Name = Valor(nome)


class Input:
    def __init__(self):
        self.cont = {}
        self.SoilContour = Obj("SoilContour")
        self.SoilContour._p["initializerectangular"] = lambda *a: LOG.append(("contorno", a))
        self.InitialPhase = Phase("InitialPhase")
        self.Phases = [self.InitialPhase]
        self.Soillayers = []
        for c in ("EmbeddedBeams", "Plates", "PointLoads", "SurfaceLoads", "Soils", "Beams"):
            setattr(self, c, Colecao(c))
        self.objs = {}
        self.geom = []

    def _n(self, t):
        self.cont[t] = self.cont.get(t, 0) + 1
        return f"{t}_{self.cont[t]}"

    def _novo(self, t, **kw):
        o = Obj(self._n(t), **kw)
        self.objs[str(o)] = o
        return o

    def __getattr__(self, k):
        if k in self.__dict__.get("objs", {}):
            return self.objs[k]
        raise AttributeError(k)

    def _cmd(self, nome, *a):
        LOG.append((nome,) + tuple(_r(x) for x in a))
        if nome in RECUSAR or (nome + "*" in RECUSAR and a):
            raise RuntimeError(f"{nome}: recusado (fake)")

    def setproperties(self, *a): self._cmd("setproperties", *a)
    def borehole(self, x, y): self._cmd("borehole", x, y); return self._novo("Borehole")

    def soillayer(self, esp):
        self._cmd("soillayer", esp)
        sl = self._novo("Soillayer", Soil=self._novo("Soil"))
        self.Soillayers.append(sl)
        return sl

    def soilmat(self, *a): self._cmd("soilmat", *a); return self._novo("SoilMat")
    def platemat(self, *a): self._cmd("platemat", *a); return self._novo("PlateMat")

    def embeddedbeammat(self, *a):
        self._cmd("embeddedbeammat", *a)
        m = self._novo("EmbeddedBeamMat")
        for k, v in zip(a[::2], a[1::2]):
            m._p[k] = Valor(v)
        return m

    def gotostructures(self): self._cmd("gotostructures")
    def gotomesh(self): self._cmd("gotomesh")
    def gotostages(self): self._cmd("gotostages")

    def embeddedbeam(self, p1, p2):
        self._cmd("embeddedbeam", p1, p2)
        self.geom.append((p1[0], p1[1], p1[2], p2[2]))
        eb = self._novo("EmbeddedBeam")
        self.EmbeddedBeams.append(eb)
        return [self._novo("Point"), self._novo("Point"), self._novo("Line", EmbeddedBeam=eb)]

    def setmaterial(self, obj, *a): self._cmd("setmaterial", obj, *a)
    def surface(self, *pts): self._cmd("surface", *pts); return self._novo("Polygon")

    def plate(self, poly):
        self._cmd("plate", poly)
        p = self._novo("Plate")
        self.Plates.append(p)
        return p

    def surfload(self, poly):
        self._cmd("surfload", poly)
        s = self._novo("SurfaceLoad")
        self.SurfaceLoads.append(s)
        return s

    def pointload(self, *a):
        self._cmd("pointload", *a)
        p = self._novo("PointLoad")
        self.PointLoads.append(p)
        return [self._novo("Point"), p]

    def mesh(self, *a): self._cmd("mesh", *a); return "Generated 12345 elements"
    def selectmeshpoints(self): self._cmd("selectmeshpoints"); return 10001

    def phase(self, anterior):
        self._cmd("phase", anterior)
        f = Phase(self._n("Phase"))
        self.Phases.append(f)
        return f

    def activate(self, obj, fase):
        self._cmd("activate", obj if not isinstance(obj, list) else getattr(obj, "Name", obj), fase)

    def calculate(self): self._cmd("calculate")
    def save(self, p): self._cmd("save", p)
    def view(self, fase): self._cmd("view", fase); return 10002


class Server:
    def __init__(self):
        self.n = 0

    def new(self):
        LOG.append(("new",))
        ENTRADA.__init__()

    def open(self, p):
        LOG.append(("open", p))


# ---------------------------------------------------------------------- Output falso
class Tipos:
    def __init__(self, prefixo, nomes):
        for n in nomes:
            setattr(self, n, prefixo + "." + n)
        self.Name = Valor(prefixo)

    def echo(self):
        return ", ".join(k for k in self.__dict__ if k != "Name")


class Output:
    def __init__(self, entrada):
        self.e = entrada
        self.curva = []
        self.ResultTypes = Obj("ResultTypes", Soil=Tipos("Soil", ["Uz", "Ux", "Uy"]),
                               EmbeddedBeam=Tipos("EmbeddedBeam", ["X", "Y", "Z", "N", "Q12", "Q13", "M2", "M3", "Tskin"]))
        passos = [Obj(f"Step_{i}", Reached=Obj("Reached", SumMstage=Valor(i / 20))) for i in range(1, 21)]
        # no PLAXIS real, a Identification lida no Output traz o nome interno da fase entre colchetes
        self.Phases = [Phase("Initial phase [InitialPhase]"), Phase("Estacas [Phase_1]"), Phase("Carga [Phase_2]")]
        for f in self.Phases:
            f._p["Steps"] = Valor(passos)
        self.Nodes = []

    def addcurvepoint(self, tipo, x, y, z):
        LOG.append(("addcurvepoint", tipo, x, y, z))
        self.Nodes.append(Obj(f"Node_{len(self.Nodes)}", xyz=(x, y, z)))

    def update(self): LOG.append(("update",))

    def getcurveresults(self, no, passo, tipo):
        m = float(passo.Reached.SumMstage)
        return -0.02 * m / (1.0 - 0.6 * m)          # recalque crescente, curva não linear

    def getresults(self, passo, tipo, loc):
        pontos = []
        for eb in self.e.EmbeddedBeams:
            pontos.append(eb)
        xs, ys, zs, ns = [], [], [], []
        for (x, y, zt, zp) in GEOM or self.e.geom:
            for k in range(11):
                z = zt + (zp - zt) * k / 10
                xs.append(x); ys.append(y); zs.append(z)
                ns.append(-800.0 * (1 - 0.7 * k / 10))
        nome = str(tipo).split(".")[-1]
        return {"X": xs, "Y": ys, "Z": zs, "N": ns, "Tskin": [56.0] * len(xs)}.get(nome, [0.0] * len(xs))


GEOM = []        # o teste preenche com (x, y, z_topo, z_ponta) de cada estaca
ENTRADA = Input()
SAIDA = None


def new_server(host="localhost", porta=10000, password=None):
    global SAIDA
    LOG.append(("new_server", porta))
    if porta == 10000:
        return Server(), ENTRADA
    if SAIDA is None or porta == 10001:
        SAIDA = Output(ENTRADA)
    return Server(), SAIDA
