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

        # 5) solo: exemplo, edição, vírgula e milhar, avisos, desfazer
        await pg.evaluate("c => __app.carregarContrato(c)", c)
        await pg.click("#tabs button[data-t=solo]")
        checar("Solo não informado" in await pg.inner_text("#warns") or "Solo não informado" in await pg.evaluate("document.getElementById('warns').textContent"), "avisa quando falta o solo")
        await pg.click("#camAdd")
        checar("falta" in await pg.evaluate("document.getElementById('warns').textContent"), "camada nova acusa campos vazios")
        await pg.click("#camEx")
        async def poe(i, v):
            await pg.fill("#" + i, v); await pg.press("#" + i, "Tab")
        await poe("soloNA", "-2,5"); await poe("cam0_espessura", "4,5"); await poe("cam0_E", "12.000"); await poe("cam1_qb", "2500")
        foco = await pg.evaluate("document.activeElement.id")
        s = await pg.evaluate("__app.contrato().solo")
        checar(s["nivel_agua"] == -2.5 and s["camadas"][0]["espessura"] == 4.5 and s["camadas"][0]["E"] == 12000 and s["camadas"][1]["qb"] == 2500, "NA, vírgula decimal e 12.000 = doze mil")
        checar(bool(foco), "Tab mantém o foco entre os campos")
        await poe("mod_fck", "30")
        checar(await pg.evaluate("__app.contrato().modelo_estacas.fck_MPa") == 30, "fck vai no contrato")
        # modelos constitutivos
        import sys as _s
        _s.path.insert(0, os.path.join(RAIZ, "python"))
        import locacao_plaxis3d as LP
        js = await pg.evaluate("Object.fromEntries(Object.entries(MODELOS_SOLO).map(([k, m]) => [k, [m.nome, m.campos]]))")
        checar(js == {k: [m["nome"], list(m["campos"])] for k, m in LP.MODELOS_SOLO.items()}, "modelos iguais na tela e no leitor Python")
        checar(await pg.evaluate("Object.values(MODELOS_SOLO).every(m => m.campos.every(k => CAMPOS[k]))"), "todo parâmetro tem rótulo")
        await pg.select_option("#cam1_modelo", "HS")
        checar(await pg.locator("#cam1_E").count() == 0 and await pg.input_value("#cam1_pref") == "100", "Hardening Soil troca os campos")
        await poe("cam1_E50", "40.000")
        c1 = await pg.evaluate("__app.contrato().solo.camadas[1]")
        checar(c1["modelo"] == "HS" and c1["E50"] == 40000 and c1["Eoed"] == 40000 and c1["Eur"] == 120000 and "E" not in c1, "HS no contrato, com Eoed e Eur sugeridos")
        checar(not LP.problemas_camada(c1), "HS aceito pelo leitor Python")
        await poe("cam1_Eur", "30000")
        checar("Eur precisa ser maior" in await pg.evaluate("document.getElementById('warns').textContent") and LP.problemas_camada(await pg.evaluate("__app.contrato().solo.camadas[1]")), "Eur < E50 acusado na tela e no Python")
        await pg.select_option("#cam1_modelo", "MC")
        checar(await pg.input_value("#cam1_E") == "60000", "voltar ao Mohr-Coulomb recupera E'")
        await poe("cam1_qb", "0")
        checar("sem resistência de ponta" in await pg.evaluate("document.getElementById('warns').textContent"), "avisa ponta com q_b = 0")
        await pg.click("#btnUndo")
        checar(await pg.input_value("#cam1_qb") == "2500", "desfazer volta o solo")
        checar(await pg.locator("#semLocal").is_visible() is False and await pg.evaluate("document.getElementById('comLocal').hidden"), "sem servidor local, sem botão de rodar")
        await pg.click(".cam[data-i='1'] button[data-a=sobe]")
        checar(await pg.input_value("#cam0_nome") == "Areia compacta (exemplo)", "reordenar camadas")
        await pg.click("#btnUndo")
        checar(await pg.locator("#perfil svg").count() == 1, "perfil desenhado")
        await pg.screenshot(path=os.path.join(RAIZ, "tests", "smoke_solo.png"))
        com_solo = await pg.evaluate("__app.contrato()")
        with open(os.path.join(RAIZ, "exemplos", "exemplo_com_solo_plaxis3d.json"), "w", encoding="utf-8") as fh:
            com_solo["projeto"]["nome"] = "Exemplo com solo"
            json.dump(com_solo, fh, indent=2, ensure_ascii=False)
        await pg.wait_for_timeout(600); await pg.reload()
        checar(await pg.input_value("#cam0_E") == "12000", "solo lembrado ao recarregar")

        # 6) reabrir o JSON
        n = await pg.evaluate("c => __app.carregarContrato(c)", c)
        checar(n == 9 and await pg.evaluate("__app.S.solo.camadas.length") == 0, "JSON sem solo reabre e não mistura o solo anterior")
        await pg.evaluate("c => __app.carregarContrato(c)", com_solo)
        checar(await pg.input_value("#cam0_espessura") == "4.5" and await pg.input_value("#mod_fck") == "30", "JSON com solo reabre com camadas e opções")

        await pg.screenshot(path=os.path.join(RAIZ, "tests", "smoke.png"))
        checar(not erros, "sem erros de JavaScript " + str(erros))
        await b.close()
    print("\n{} falha(s)".format(len(falhas)))
    return 1 if falhas else 0

sys.exit(asyncio.run(main()))
