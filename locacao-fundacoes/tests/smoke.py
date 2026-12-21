# -*- coding: utf-8 -*-
"""Teste de fumaça do app no navegador (Playwright). Gera exemplos/exemplo_plaxis3d.json."""
import asyncio, json, os, sys
from playwright.async_api import async_playwright

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CHROME = os.environ.get("CHROMIUM_PATH", "/usr/bin/google-chrome")


def perto(a, b, tol=1e-3):
    return abs(a - b) <= tol


async def main():
    falhas = []
    def checar(cond, msg):
        print(("ok    " if cond else "FALHA ") + msg)
        if not cond:
            falhas.append(msg)

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1500, "height": 900})
        erros = []
        pg.on("pageerror", lambda e: erros.append(str(e)))
        await pg.goto("file://" + os.path.join(RAIZ, "index.html"))
        await pg.evaluate("localStorage.clear()")
        await pg.reload()

        # 1) DXF
        await pg.click("#tabs button[data-t=dxf]")
        await pg.set_input_files("#fileDxf", os.path.join(RAIZ, "exemplos", "planta_teste.dxf"))
        await pg.wait_for_timeout(300)
        checar(await pg.input_value("#dxfUnit") == "0.01", "unidade cm pelo $INSUNITS")
        await pg.click("#dxfDetect")
        els = {e["nome"]: e for e in await pg.evaluate("__app.S.elementos")}
        checar(len([e for e in els.values() if e["tipo"] == "sapata"]) == 3, "3 sapatas (pilar dentro de S1 descartado)")
        checar(len([e for e in els.values() if e["tipo"] == "estaca"]) == 6, "6 estacas (círculos concêntricos contam uma vez)")
        checar(perto(els["S2"]["rot"], 30) and perto(els["S2"]["L"], 2.2) and perto(els["S2"]["W"], 1.8), "S2 girada 30° com 2,2 × 1,8 m")
        s3 = [e for e in els.values() if e["tipo"] == "sapata" and e["nome"] not in ("S1", "S2")][0]
        checar(perto(s3["L"], 1.6) and perto(s3["W"], 2.5), "sapata sem rótulo: L = 1,6 (x), W = 2,5 (y)")
        checar(perto(els["E1"]["x"], 612350) and perto(els["E1"]["y"], 7801208) and perto(els["E1"]["D"], 0.5), "E1 nomeada pelo texto, posição e D")
        d06 = [e for e in els.values() if e["tipo"] == "estaca" and perto(e.get("D", 0), 0.6)]
        checar(len(d06) == 1, "bloco escalado 1,2 → D = 0,6 m")

        # 2) clique com captura no centro de círculo do DXF
        await pg.keyboard.press("e")
        sx, sy = await pg.evaluate("__app.toScr(612355.03, 7801208.02)")
        bx = await pg.locator("#cv").bounding_box()
        await pg.mouse.click(bx["x"] + sx, bx["y"] + sy)
        ult = await pg.evaluate("__app.S.elementos.at(-1)")
        checar(perto(ult["x"], 612355) and perto(ult["y"], 7801208), "clique capturado no centro do círculo")
        await pg.keyboard.press("Control+z")
        checar(await pg.evaluate("__app.S.elementos.length") == 9, "desfazer remove o clique")

        # 3) contrato
        c = await pg.evaluate("__app.contrato()")
        checar(c["formato"] == "locacao-fundacoes-plaxis3d" and c["versao"] == 1, "cabeçalho do contrato")
        checar(c["origem_global"] == {"x": 612339, "y": 7801198}, "origem = canto mínimo arredondado")
        s2 = [s for s in c["sapatas"] if s["nome"] == "S2"][0]
        checar(perto(s2["x"], 7) and perto(s2["y"], 2) and len(s2["cantos"]) == 4, "S2 em coordenadas locais com 4 cantos")
        c["projeto"]["nome"] = "Planta de teste"
        with open(os.path.join(RAIZ, "exemplos", "exemplo_plaxis3d.json"), "w", encoding="utf-8") as fh:
            json.dump(c, fh, indent=2, ensure_ascii=False)

        # 4) colar
        await pg.click("#tabs button[data-t=tab]")
        await pg.click("#pasteExample"); await pg.select_option("#pasteReplace", "1"); await pg.click("#pasteGo")
        els = await pg.evaluate("__app.S.elementos")
        checar(len(els) == 7, "colagem: 7 linhas")
        checar(perto(els[0]["x"], 612340) and perto(els[0]["cz"], -1.5) and perto(els[0]["L"], 2.0), "vírgula decimal e Df → cz = −Df")
        checar(els[3]["tipo"] == "estaca" and perto(els[3]["D"], 0.5) and perto(els[3]["comp"], 14) and els[3]["grupo"] == "B4", "estaca colada com D, comp e grupo")
        sem = "612000;7800000\n612001,5;7800002,25\n"
        r = await pg.evaluate("t => __app.importarColado(t)", sem)
        checar(r["n"] == 2, "colagem sem cabeçalho (x;y)")

        # 5) reabrir o JSON
        n = await pg.evaluate("c => __app.carregarContrato(c)", c)
        checar(n == 9, "JSON reabre no app")

        await pg.screenshot(path=os.path.join(RAIZ, "tests", "smoke.png"))
        checar(not erros, "sem erros de JavaScript " + str(erros))
        await b.close()
    print("\n{} falha(s)".format(len(falhas)))
    return 1 if falhas else 0

sys.exit(asyncio.run(main()))
