# Estacas no PLAXIS 3D (embedded beam) · em desenvolvimento

Monta, calcula e lê o resultado de **estacas verticais** no PLAXIS 3D 2024.2 por Python: estaca isolada, grupos com
bloco de coroamento (placa) e qualquer locação vinda do app **locacao-fundacoes** (contrato v1).

Segue o padrão do repositório (`sapata/`) e dos programas de cortina (`cortina-atirantada`, `solo-grampeado`):
Enter aceita o padrão, cada comando tenta as grafias conhecidas e grava no log qual funcionou, nada do que já foi
validado em `sapata/` mudou, e tudo que ainda não rodou no PLAXIS real está marcado **[não testado]**.

## Como usar

**App (recomendado):** dois cliques em **`APP_ESTACAS.bat`**. Abre `http://127.0.0.1:8770` no navegador com o app de
locação ligado ao PLAXIS 3D: posicione as estacas, preencha a aba **Solo** e, na aba **PLAXIS 3D**, informe a senha do
servidor de scripts e clique em **Rodar no PLAXIS 3D**. O andamento, a curva carga × recalque, a força normal e a
tabela por estaca aparecem na mesma tela. Deixe a janela preta aberta. Rodar cria um projeto novo: salve antes o que
estiver aberto no PLAXIS. Cada rodada fica numa pasta própria em `resultados\`. O servidor só atende este
computador, e a senha não é gravada.

**Sem o app:**

1. Deixe o **PLAXIS 3D Input** aberto com o servidor de scripts ativo (porta 10000).
2. Dois cliques em **`ESTACAS_PLAXIS3D.bat`**: pergunta tudo no terminal (Enter = exemplo padrão), mostra o resumo
   com os valores calculados, cria o modelo, calcula e salva em `resultados\<caso>\`.
   - Ou arraste um `.json` sobre `windows\RODAR_CASO_JSON.bat`: serve um caso salvo **ou o JSON exportado pelo
     app de locação** (`<projeto>_plaxis3d.json`); o solo vem da aba Solo do app.
     Sem solo no arquivo, o programa mostra o resumo e **para**, em vez de calcular com o solo de exemplo.
   - `windows\CONFERIR_CASO_JSON.bat` só mostra o resumo e os avisos, sem abrir o PLAXIS.
3. Com o projeto calculado aberto, **`RESULTADOS_ESTACAS.bat`** lê o Output do caso mais recente.

Senha do servidor do **3D** (é outra, diferente da do 2D): variável `PLAXIS_PASSWORD`, arquivo
`windows\senha_plaxis3d.txt` (fora do Git) ou digitada a cada execução. Se o Python do sistema não achar o
`plxscripting`, o programa procura nas pastas usuais do Python do PLAXIS; se não achar, use `--plaxis-python <site-packages>`.

Linha de comando:

```
python programa_estacas.py                                   perguntas no terminal
python programa_estacas.py --projeto exemplos\grupo_2x2_bloco.json
python programa_estacas.py --locacao obra_plaxis3d.json --projeto meu_solo.json
python programa_estacas.py --projeto caso.json --so-conferir  (sem PLAXIS)   --so-montar  (sem calcular)
python resultados_estacas.py [--pasta resultados\<caso>] [--abrir]
```

## O que o modelo faz

| Parte | Como | Origem |
|---|---|---|
| Projeto, contorno, unidades (kN, m, dia) | igual à sapata | [validado] |
| Modelo constitutivo | por camada: Mohr-Coulomb, Hardening Soil, HS small, Soft Soil, Modified Cam-Clay ou Linear Elastic; drenado ou não drenado A. Os parâmetros são relidos do PLAXIS e diferenças viram aviso | Mohr-Coulomb drenado [validado] em `sapata/`; números e atributos dos demais confirmados pelo `soiltest/` no 2024.2, sem rodada neste modelo; OCR do material [não testado] |
| Solo | borehole no canto, uma `soillayer` por camada (a última vai até o fundo); NA pelo `Head` do borehole | [validado] com 1 camada; várias camadas [não testado] |
| Estaca | `embeddedbeam` do **topo para a ponta** (então *start* = topo), seção circular maciça | [tutorial] |
| Material da estaca | `embeddedbeammat` num comando só, com os mesmos identificadores do tutorial; se recusado, propriedade por propriedade | [tutorial] |
| Peso do embedded beam | γ = γ_concreto − γ médio do solo ao longo da estaca (o embedded beam se sobrepõe ao solo; o tutorial usa 6 kN/m³) | [tutorial] |
| Módulo da estaca | informado, ou Ecs da NBR 6118:2014, item 8.2.8 (αE = 1,0) | entrada |
| Resistência lateral | `AxialSkinResistance` "Linear": T = q_s·π·D por camada, ajustada a uma reta por mínimos quadrados (preserva o atrito total); ou T_start/T_end informados | cálculo do programa |
| Resistência de ponta | `FMax` = q_b·π·D²/4 da camada da ponta; ou informado | cálculo do programa |
| Ligação no topo | padrão do PLAXIS (Pile, Top, Rigid), sem mudar | Bentley Communities |
| Bloco (grupo) | uma placa elástica por grupo em z = topo das estacas, retângulo das estacas ± (D/2 + folga) | [validado] (receita da placa da sapata) |
| Carga no bloco | distribuída na placa (`surfload`, sigz = −F/área) ou pontual no centro | distribuída [validado]; pontual [não testado] |
| Carga na estaca isolada | `pointload` no topo, Fz = −F | [tutorial] |
| Malha | preset (very coarse … very fine) | [validado] |
| Curva | ponto de curva no topo de cada estaca isolada e no centro de cada bloco (até 20) | [validado] |
| Fases | Initial (K0) → **Estacas** (ativa os embedded beams e os blocos; estaca instalada sem efeito de instalação) → **Carga** (zera deslocamentos; passo máximo = 1/n) | [validado] + `activate EmbeddedBeams` [tutorial] |
| Resultados | curva carga × recalque (ΣMstage × F, −Uz); N ao longo de cada estaca (getresults da fase inteira, separado por x, y); atrito mobilizado e comparação com R_lateral + R_ponta | curva [validado]; N e Tskin [não testado] |

Identificadores [tutorial] copiados do log de comandos oficial da Bentley, *PLAXIS 3D Tutorial 01 – Foundation in
overconsolidated clay – Case C (Pile-raft foundation)*, versão 2025.1:
`_embeddedbeam (6 6 -2) (6 6 -22)`, `_embeddedbeammat "Identification" … "MaterialType" "Elastic" "Gamma" 6
"CrossSectionType" "Predefined" "PredefinedCrossSectionType" "Solid circular beam" "Diameter" 1.5 "E" 30000000
"AxialSkinResistance" "Linear" "TSkinStartMax" 200 "TSkinEndMax" 500 "FMax" 10000`,
`_setmaterial Line_6.EmbeddedBeam PileFoundation`, `_pointload 6 6 0`, `_set PointLoad_1_1.Fz Phase_3 -11650`,
`_activate EmbeddedBeams Phase_1`.

## Entradas

Caso em JSON (veja `exemplos/`): `id`, `titulo`, `nivel_agua`, `camadas` (nome, espessura, γ, γsat,
`modelo`, `drenagem`, parâmetros do modelo, **q_s**, **q_b**; ver `locacao-fundacoes/CONTRATO.md`), `estaca` (fck ou E, γ do concreto, γ do embedded beam ou automático, modo de resistência),
`estacas` (nome, x, y, z_topo, comprimento, D, carga_kN, grupo; opcionais TSkinStartMax/TSkinEndMax/FMax por estaca),
`blocos` (criar, espessura, folga, E, γ, ν, tipo de carga), `carga` (fator, passos, carga padrão), `malha`,
`dominio` (vazio = automático).

Domínio automático: folga lateral = máx(10·D, 0,5·L, 5 m) além das estacas e blocos; fundo = ponta mais funda +
máx(5 m, 0,5·L). Se as estacas vierem da locação, vale o domínio sugerido pelo app (com o fundo pelo menos 2 m abaixo
da ponta). Avisos: ponta perto do fundo, estaca perto da borda (< 5·D), espaçamento < 2,5·D, topos diferentes no bloco.

Os valores de q_s e q_b são entrada do engenheiro (por exemplo, de Aoki-Velloso ou Décourt-Quaresma); o programa não
os estima.

## Saídas (`resultados\<caso>\`)

`caso.json` (o que rodou), `<caso>.p3d`, `modelo_info.json` (cada comando e a grafia que funcionou),
`ultimo_modelo_estacas.json` (para os resultados), e depois do `resultados_estacas.py`:
`estacas_curva.csv/.png`, `estacas_N.csv/.png`, `estacas_resumo.csv` (compressão positiva) e `extracao_log.json`.

`estacas3d/contrato_locacao.py` é cópia de `locacao-fundacoes/python/locacao_plaxis3d.py`: ao mudar o contrato,
atualize as duas.

## Testes (sem PLAXIS)

`windows\TESTES_SEM_PLAXIS.bat` ou `python testes/teste_fluxo_falso.py`: roda os 3 exemplos, a locação de exemplo e
o caminho alternativo do material com um `plxscripting` falso, e confere as contas (atrito total, F_max, Ecs, γ).
`python testes/teste_app_local.py` testa o app local de ponta a ponta (servidor, tela e os seis modelos de solo).
O falso aceita qualquer grafia: ele testa o fluxo, não os nomes da API real.

## Primeira rodada real (o que conferir)

1. `exemplos\tutorial_bentley_caso_c_estaca.json` (parâmetros da estaca do tutorial, sem o radier): confirma
   embeddedbeam, embeddedbeammat, setmaterial, pointload e activate.
2. `exemplos\grupo_2x2_bloco.json`: confirma várias camadas, placa com estacas, surfload e as duas curvas.
3. `resultados_estacas.py`: confirmar os nomes de `ResultTypes.EmbeddedBeam` (o log grava a lista que o Output
   devolve); se N vier vazio, me mande o `extracao_log.json`.
Depois de validar, trocar [não testado] por [validado] no README e no `CHANGELOG.md`.

## Limitações

Estacas verticais e circulares; solo em camadas horizontais e NA único; sem efeito de instalação (wished-in-place);
sem carga horizontal ou momento; bloco como placa (não volume); atrito "Linear" (sem "Layer dependent" nem
multi-linear). Sapatas do contrato de locação são ignoradas aqui.

## Referências

- BENTLEY SYSTEMS / SEEQUENT. *PLAXIS 3D 2025.1 Tutorial Manual*, Lição 1 (Caso C) e log de comandos
  `PLAXIS_3D_Tutorial_01_Foundation in overconsolidated clay - Case C.p3dlog`.
- BENTLEY SYSTEMS. *PLAXIS 3D Reference Manual* e *Command reference* (Help > Command reference no programa).
- BENTLEY COMMUNITIES. *PLAXIS 3D command compatibility notes*; *Visualization issue of embedded beam connections*
  (padrão Pile/Top/Rigid).
- ABNT. *NBR 6118:2014 – Projeto de estruturas de concreto – Procedimento*, item 8.2.8.
- ABNT. *NBR 6122:2022 – Projeto e execução de fundações*.
