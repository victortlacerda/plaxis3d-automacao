/* Sapatas no app de locação. O servidor de sapatas3d acrescenta este arquivo no fim da página
   locacao-fundacoes/index.html, que continua igual para os outros modeladores. Usa e troca funções globais dela. */
(() => {
  const PADRAO = { fck_MPa: 25, fator_carga: 3, passos: 30, malha: "medium", refino: 0.25 }, CHAVE = "sapatas-plaxis3d-modelo";
  let mod = { ...PADRAO };
  try { mod = { ...mod, ...JSON.parse(localStorage.getItem(CHAVE) || "{}") }; } catch (e) { }
  const FAIXA = { fck_MPa: v => v >= 10 && v <= 50, fator_carga: v => v >= 1, passos: v => v >= 1, refino: v => v > 0 && v <= 1 };
  const temEstaca = () => S.elementos.some(e => e.tipo === "estaca");

  /* ---------------- painel ---------------- */
  document.title = "Sapatas → PLAXIS 3D";
  document.querySelector("header h1").textContent = "Sapatas → PLAXIS 3D";
  const est = document.createElement("style");
  est.textContent = `.so-sapatas #camadas label:has([data-k="qs"]),.so-sapatas #camadas label:has([data-k="qb"]){display:none}#gMapa text{pointer-events:none}#gMapa polygon{cursor:pointer}#res .numeros{display:flex;flex-wrap:wrap;gap:10px 34px;margin:12px 0}#res .numeros b{display:block;font-size:20px;font-variant-numeric:tabular-nums}#res .numeros span{color:var(--muted);font-size:12px}`;
  document.head.append(est);
  const secEst = $("mod_fck").closest(".sec"), sec = document.createElement("div");
  secEst.hidden = true; secEst.style.display = "none";
  sec.className = "sec";
  sec.innerHTML = `<h3>Modelo das sapatas</h3><div class="grid3">
    <label class="f">fck (MPa)<input inputmode="decimal" id="sap_fck_MPa"></label>
    <label class="f">Carga até (× serviço)<input inputmode="decimal" id="sap_fator_carga"></label>
    <label class="f">Passos mínimos<input inputmode="decimal" id="sap_passos"></label>
    <label class="f">Malha<select id="sap_malha">${["very coarse", "coarse", "medium", "fine", "very fine"].map(m => `<option>${m}</option>`).join("")}</select></label>
    <label class="f">Refino nas sapatas<input inputmode="decimal" id="sap_refino"></label></div>
    <p class="note">A <b>Carga</b> da tabela é a de serviço. O cálculo sobe todas as cargas juntas até o múltiplo escolhido, para mostrar a folga até a ruptura. No refino, valor menor é malha mais fina: 0,1 foi o usado na sapata já validada; 1 desliga.</p>`;
  secEst.before(sec);
  const mostra = () => { for (const k in PADRAO) $("sap_" + k).value = mod[k]; };
  const guarda = () => { try { localStorage.setItem(CHAVE, JSON.stringify(mod)); } catch (e) { } };
  for (const k in PADRAO) $("sap_" + k).addEventListener("change", () => {
    const el = $("sap_" + k);
    if (k === "malha") mod.malha = el.value;
    else { let v = num(el.value); if (isFinite(v) && FAIXA[k](v)) mod[k] = k === "passos" ? Math.round(v) : v; else toast({ fck_MPa: "fck entre 10 e 50 MPa.", refino: "Refino maior que 0 e até 1.", fator_carga: "O múltiplo precisa ser 1 ou mais." }[k] || "Valor inválido."); }
    mostra(); guarda(); renderExport();
  });
  mostra();

  /* ---------------- domínio: só as sapatas, com mais folga e profundidade que o sugerido pela página ---------------- */
  const dominio0 = window.dominioSugerido;
  window.dominioSugerido = () => {
    const sap = S.elementos.filter(e => e.tipo === "sapata"); if (!sap.length) return dominio0();
    const b = bbox(sap), lado = Math.max(...sap.map(e => Math.max(e.L, e.W))), dig = v => isFinite(v) && v > 0;
    const margemAuto = Math.max(3 * lado, 5), profAuto = Math.ceil(Math.max(...sap.map(e => -e.cz + 4 * lado), 5));
    const margem = dig(S.dominio.margem) ? S.dominio.margem : margemAuto, profundidade = dig(S.dominio.profundidade) ? S.dominio.profundidade : profAuto;
    return { xmin: b.x0 - margem, xmax: b.x1 + margem, ymin: b.y0 - margem, ymax: b.y1 + margem, profundidade, margem, margemAuto, profAuto };
  };
  $("domKv").nextElementSibling.textContent = "Automático: folga = máx(3 × maior lado, 5 m); profundidade = 4 × maior lado abaixo da sapata mais funda. Deixe em branco para usar o automático.";

  /* ---------------- contrato e conferências ---------------- */
  const contrato0 = window.contrato, carregar0 = window.carregarContrato, conferencias0 = window.conferencias;
  window.contrato = () => ({ ...contrato0(), modelo_sapatas: { ...mod } });
  window.carregarContrato = obj => {
    const n = carregar0(obj), m = obj.modelo_sapatas || {};
    mod = { ...PADRAO }; for (const k in PADRAO) if (m[k] !== undefined && m[k] !== null) mod[k] = m[k];
    mostra(); guarda(); return n;
  };
  window.conferencias = () => {
    const sap = S.elementos.filter(e => e.tipo === "sapata"), W = conferencias0().filter(w => !/estaca\(s\) sem carga/.test(w));
    document.body.classList.toggle("so-sapatas", !temEstaca());
    const ks = ["nome", "espessura", "E", "c", "phi"];
    if (S.solo.camadas.some(c => SOLO_EXEMPLO.camadas.some(x => ks.every(k => c[k] === x[k])))) W.unshift("SOLO DE EXEMPLO: há camada com os valores de exemplo; o resultado não serve para projeto.");
    if (temEstaca()) W.unshift("As estacas da planta não entram neste cálculo: aqui só as sapatas.");
    if (S.elementos.length && !sap.length) W.unshift("Nenhuma sapata na planta.");
    const sem = sap.filter(e => !(e.carga > 0));
    if (sem.length) W.push(sem.length === sap.length ? "Nenhuma sapata tem carga: preencha a coluna Carga na tabela." : `Sem carga, entram só com o peso próprio: ${sem.slice(0, 6).map(e => e.nome).join(", ")}${sem.length > 6 ? "…" : ""}.`);
    return W;
  };
  Object.assign(window.__app, { contrato: window.contrato, carregarContrato: window.carregarContrato });

  /* ---------------- resultados ---------------- */
  // tons de azul: quanto mais escuro, maior o recalque
  const tom = f => { const a = [214, 229, 248], b = [18, 72, 150]; return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * f)).join(",")})`; };
  function mapa(fig, r, escolhida) {
    const rec = new Map(r.resumo.map(l => [l.sapata, l.recalque_mm])), vs = [...rec.values()].filter(temNum), a = Math.min(...vs), b = Math.max(...vs);
    const P = r.sapatas.flatMap(s => s.cantos), x0 = Math.min(...P.map(p => p[0])), x1 = Math.max(...P.map(p => p[0])), y0 = Math.min(...P.map(p => p[1])), y1 = Math.max(...P.map(p => p[1]));
    const svg = fig.querySelector("svg"), w = Math.max(280, svg.clientWidth || 420), h = 320, m = 26, k = Math.min((w - 2 * m) / (x1 - x0), (h - 2 * m) / (y1 - y0));
    const ox = (w - k * (x1 - x0)) / 2, oy = (h - k * (y1 - y0)) / 2, X = x => ox + (x - x0) * k, Y = y => h - oy - (y - y0) * k;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`); svg.setAttribute("height", h);
    svg.innerHTML = r.sapatas.map(s => { const v = rec.get(s.nome), f = temNum(v) ? (b - a > 1e-6 ? (v - a) / (b - a) : .5) : 0, cab = s.B * k > 34;
      return `<polygon data-s="${esc(s.nome)}" points="${s.cantos.map(p => X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join(" ")}" fill="${temNum(v) ? tom(f) : "#eee"}" stroke="${s.nome === escolhida ? "#14233b" : "#7f93ad"}" stroke-width="${s.nome === escolhida ? 2.5 : 1}"><title>${esc(s.nome)}: ${n1(v, 1)} mm</title></polygon>`
        + (cab ? `<text x="${X(s.x)}" y="${Y(s.y) - 1}" text-anchor="middle" font-size="11" font-weight="600" fill="${f > .5 ? "#fff" : "#14233b"}">${esc(s.nome)}</text><text x="${X(s.x)}" y="${Y(s.y) + 12}" text-anchor="middle" font-size="11" fill="${f > .5 ? "#fff" : "#14233b"}">${n1(v, 1)}</text>` : ""); }).join("");
  }
  window.mostrarResultado = r => {
    const g = new Map(); for (const p of r.curva || []) g.set(p.ponto, [...(g.get(p.ponto) || []), p]);
    const curva = [...g].map(([nome, ps]) => ({ nome, p: [[0, 0], ...ps.map(p => [p.carga_kN, p.recalque_mm])].filter(p => p.every(temNum)) }));
    const linhas = r.resumo || [], comMapa = linhas.some(l => temNum(l.recalque_mm)), st = { s: linhas[0] && linhas[0].sapata };
    const fa = r.fator_atingido, d = r.distorcao, ab = v => temNum(v) ? n1(Math.abs(v), 1) : "–";
    const nao = (v, l) => temNum(v) ? n1(v) : l.carga_kN > 0 && g.has(l.sapata) ? "não atingida" : "–";
    const recs = linhas.map(l => l.recalque_mm).filter(temNum);
    const parou = r.parou && temNum(fa) ? `<div class="erro"${fa >= 1 ? ' style="border-color:#b26a00;background:#fdf8ee"' : ""}><b>${fa < 1 ? "O cálculo parou antes da carga de serviço" : "O cálculo parou antes do múltiplo pedido"}</b>: chegou a ${n1(fa, 2)} × a carga de serviço, de ${n1(r.fator, 2)} × pedidos. Pode ser ruptura do solo ou problema numérico; confira os pontos de plastificação no PLAXIS antes de tratar isso como fator de segurança.</div>`
      : r.parou ? '<div class="erro"><b>O cálculo parou antes do múltiplo pedido</b>, e não consegui ler em que carga.</div>' : "";
    abrirRes(cabRes(r.id, `<span class="note" style="margin:0">${esc(r.data || "")}</span><button class="btn" id="resPasta">Abrir pasta</button>`)
      + (r.erro ? `<div class="erro"><b>Não deu certo.</b> ${esc(r.erro)}</div>` : r.calculado ? parou : `<p class="note">Modelo montado e salvo, sem calcular: ${esc(r.projeto || "")}</p>`)
      + (recs.length || temNum(fa) ? `<div class="numeros">${temNum(fa) ? `<div><b>${r.parou ? "" : "≥ "}${n1(fa, 2)} ×</b><span>carga de serviço alcançada</span></div>` : ""}${recs.length ? `<div><b>${n1(Math.max(...recs), 1)} mm</b><span>maior recalque em serviço</span></div>` : ""}${d ? `<div><b>${d.um_para ? "1/" + n1(d.um_para) : "0"}</b><span>maior distorção, entre ${esc(d.a)} e ${esc(d.b)} (${n1(d.diferenca_mm, 1)} mm em ${n1(d.distancia_m, 2)} m)</span></div>` : ""}</div>` : "")
      + ((r.avisos || []).length ? `<details${r.erro ? "" : " open"}><summary style="cursor:pointer;font-weight:600">Avisos (${r.avisos.length})</summary><ul class="warns">${r.avisos.map(a => `<li>${esc(a)}</li>`).join("")}</ul></details>` : "")
      + `<div class="graf">${curva.length ? `<figure id="gCurva"><figcaption>Carga × recalque <select id="selCurva">${curva.map(s => `<option>${esc(s.nome)}</option>`).join("")}</select></figcaption><svg role="img" aria-label="Curva carga por recalque"></svg><div class="dica" hidden></div></figure>` : ""}${comMapa ? `<figure id="gMapa"><figcaption>Recalque em serviço (mm)</figcaption><svg role="img" aria-label="Planta das sapatas com o recalque de cada uma"></svg></figure>` : ""}</div>`
      + (linhas.length ? `<div class="rol"><table><thead><tr><th>Sapata</th><th>Carga de serviço (kN)</th><th>Tensão média (kPa)</th><th>Recalque (mm)</th><th>Giro (mm/m)</th><th>|M11| máx. (kNm/m)</th><th>|M22| máx. (kNm/m)</th><th>Carga a 25 mm (kN)</th><th>Carga a 10 % de B (kN)</th></tr></thead><tbody>${linhas.map(l => `<tr data-e="${esc(l.sapata)}"><td>${esc(l.sapata)}</td><td>${n1(l.carga_kN)}</td><td>${n1(l.tensao_kPa, 1)}</td><td>${n1(l.recalque_mm, 1)}</td><td>${n1(l.giro_mm_m, 2)}</td><td>${ab(l.M11_kNm_m)}</td><td>${ab(l.M22_kNm_m)}</td><td>${nao(l.F_25mm_kN, l)}</td><td>${nao(l.F_10pctB_kN, l)}</td></tr>`).join("")}</tbody></table></div><p class="note">Recalque, giro e momentos na carga de serviço, sem o peso próprio das sapatas. M11 e M22 seguem os eixos locais da placa no PLAXIS. As cargas a 25 mm e a 10 % de B vêm da curva, com todas as sapatas carregadas ao mesmo tempo.</p>` : "")
      + ((r.arquivos || []).length ? `<p class="note">Arquivos: ${r.arquivos.map(a => `<a href="/resultados/${encodeURIComponent(r.id)}/${encodeURIComponent(a)}" download>${esc(a)}</a>`).join(" · ")}</p>` : ""));
    const pinta = () => {
      const c = curva.find(s => s.nome === st.s) || curva[0];
      if (c) { $("selCurva").value = c.nome; grafico($("gCurva"), curva, c.nome, "Carga na sapata (kN)", { t: "Recalque (mm)", u: "mm", desce: true }, 1); }
      if (comMapa) { mapa($("gMapa"), r, st.s); $("gMapa").querySelectorAll("polygon").forEach(p => p.onclick = () => escolhe(p.dataset.s)); }
      document.querySelectorAll("#res tbody tr").forEach(tr => tr.classList.toggle("on", tr.dataset.e === st.s));
    }, escolhe = s => { st.s = s; pinta(); };
    resAtual = pinta; pinta();
    if (curva.length) $("selCurva").onchange = e => escolhe(e.target.value);
    document.querySelectorAll("#res tbody tr").forEach(tr => tr.onclick = () => escolhe(tr.dataset.e));
    $("resPasta").onclick = () => pedir("/api/abrir_pasta", { id: r.id }).then(d => toast(d.pasta), e => toast(e.message));
  };
  renderExport();
})();
