# Contrato v1: locação → modelagem no PLAXIS 3D

Arquivo JSON gerado pelo app (`<projeto>_plaxis3d.json`) e lido por `python/locacao_plaxis3d.py`.
É a única coisa que o app de modelagem no PLAXIS 3D precisa conhecer deste app.

## Convenções

| Item | Convenção |
|---|---|
| Unidades | comprimento em m, força em kN, ângulo em graus |
| Cota vertical (z) | z = 0 na superfície do terreno; negativo para baixo (profundidade = −z), como em `plaxis3d-automacao/sapata` |
| Coordenadas | `x`, `y` **locais** = globais − `origem_global`; `x_global`, `y_global` só para conferência |
| Sapata | `(x, y)` = centro; `cz` = z do plano da sapata; `L` em x e `W` em y **antes** da rotação; `rot_graus` anti-horário a partir de x; `cantos` = 4 vértices locais já rotacionados (sentido anti-horário) |
| Estaca | vertical; topo em `(x, y, z_topo)`, ponta em `(x, y, z_ponta)`, com `z_ponta = z_topo − comprimento`; diâmetro `D` |
| Domínio | `dominio_sugerido` é só ponto de partida (folga lateral e profundidade); o modelador decide o final. `app.dominio` traz `margem` e `profundidade` só quando a pessoa preencheu; `null` quer dizer automático |

Os nomes `cz`, `L`, `W`, `d` e `B = min(L, W)` são os mesmos do dicionário `P["sapata"]` do
`plaxis_sapata_interativo.py`, para a integração não precisar de tradução.

## Estrutura

```json
{
  "formato": "locacao-fundacoes-plaxis3d",
  "versao": 1,
  "gerado_em": "2026-12-20T23:59:00.000Z",
  "projeto": { "nome": "Locação" },
  "unidades": { "comprimento": "m", "forca": "kN", "angulo": "graus" },
  "convencoes": { "...": "texto explicativo, ignorado pelo leitor" },
  "origem_global": { "x": 612339, "y": 7801198 },
  "dominio_sugerido": { "xmin": -6, "xmax": 24.3, "ymin": -5.33, "ymax": 17.75, "profundidade": 19, "folga_lateral": 6 },
  "sapatas": [
    { "nome": "S2", "x": 7, "y": 2, "x_global": 612346, "y_global": 7801200,
      "cz": -1, "L": 2.2, "W": 1.8, "d": 0.5, "B": 1.8, "rot_graus": 30,
      "cantos": [[6.4974, 0.6706], [8.4026, 1.7706], [7.5026, 3.3294], [5.5974, 2.2294]],
      "carga_kN": 0, "grupo": "" }
  ],
  "estacas": [
    { "nome": "E1", "x": 11, "y": 10, "x_global": 612350, "y_global": 7801208,
      "z_topo": -1, "comprimento": 12, "z_ponta": -13, "D": 0.5,
      "carga_kN": 0, "grupo": "B1" }
  ],
  "app": { "padroes": {}, "origem": {}, "dominio": {} }
}
```

`app` guarda os padrões da tela para o JSON reabrir no app; o modelador deve ignorá-lo.

## Campos obrigatórios

- Sapata: `nome`, `x`, `y`, `cz`, `L`, `W`, `d` (`rot_graus` = 0 se faltar; `cantos` recalculados se faltarem ou não baterem).
- Estaca: `nome`, `x`, `y`, `z_topo`, `comprimento`, `D`.
- `carga_kN` e `grupo` são opcionais (0 e vazio).

## Campos opcionais do solo e do modelo

```json
"solo": { "nivel_agua": -3, "camadas": [
  { "nome": "Argila arenosa", "modelo": "MC", "drenagem": "D", "espessura": 6, "gamma_unsat": 17, "gamma_sat": 18, "E": 15000, "nu": 0.3,
    "c": 10, "phi": 25, "psi": 0, "qs": 40, "qb": 0 } ] },
"modelo_estacas": { "fck_MPa": 25, "bloco_espessura": 1, "bloco_folga": 0.15, "fator_carga": 1, "passos": 20, "malha": "medium" }
```

- `nivel_agua` é cota z (negativa abaixo do terreno). Camadas de cima para baixo; a última vai até o fundo do modelo.
- Unidades: m, kN/m³, kPa (kN/m²) e graus. Se `solo` existe, todos os campos são obrigatórios, menos `qs` e `qb`
  (exigidos só pelo modelador de estacas).
- `modelo` (padrão `MC`) define os parâmetros da camada; `drenagem` é `D` (drenado, padrão) ou `UA` (não drenado A):

| `modelo` | PLAXIS | Parâmetros |
|---|---|---|
| `MC` | Mohr-Coulomb | E, nu, c, phi, psi |
| `HS` | Hardening Soil | E50, Eoed, Eur, m, nu_ur, pref, c, phi, psi, OCR |
| `HSsmall` | HS small | os do HS + G0, gamma07 |
| `SS` | Soft Soil | lambda_mod, kappa_mod, nu_ur, c, phi, psi, OCR |
| `MCC` | Modified Cam-Clay | lambda, kappa, M, nu_ur, e_init, phi_inter, OCR |
| `LE` | Linear Elastic | E, nu |

- Os módulos do HS são os de referência, na tensão `pref`. K0nc e Rf ficam no automático do PLAXIS.
- Arquivo sem `solo` continua válido, mas o modelador de estacas não calcula sem um solo informado.

### `modelo_sapatas` (lido só pelo repositório `sapata`)

```json
"modelo_sapatas": { "fck_MPa": 25, "fator_carga": 3, "passos": 30, "malha": "medium", "refino": 0.25 }
```

`carga_kN` da sapata é a carga de serviço; a fase Carga vai até `fator_carga` × ela. `refino` é o CoarsenessFactor da
superfície das sapatas (1 = sem refino). Também aceita `gamma_concreto` (25 kN/m³) e `nu` (0,2).

## Campo opcional: radiers

Lista lida pelo repositório [`radier`](https://github.com/victortlacerda/radier) (`radier3d.contas.ler_radiers`). Os modeladores de estacas e sapatas a ignoram.

```json
"radiers": [
  { "nome": "R1", "contorno": [[0, 0], [18, 0], [18, 12], [0, 12]], "z": -1, "d": 0.8,
    "fck_MPa": 30, "E": null, "nu": 0.2, "gamma": 25, "q_kPa": 10,
    "pilares": [ { "nome": "P1", "x": 3, "y": 3, "N_kN": 1200, "a": 0.4, "b": 0.6, "rot_graus": 0 } ],
    "interface": false, "escavar": false, "ligacao_estacas": "rigida" } ],
"modelo_radier": { "fator_carga": 1, "passos": 20, "malha": "medium", "refino": 0.5 }
```

| Campo | Significado | Padrão |
|---|---|---|
| `contorno` | vértices locais, 3 ou mais, em qualquer sentido; retângulo girado também vai como vértices | obrigatório |
| `z` | base do radier (contato com o solo), que é o plano da placa; <= 0 | 0 |
| `d` | espessura (m) | 0,6 |
| `E` | módulo (kN/m²); sem ele, Ecs da NBR 6118 pelo `fck_MPa` | fck = 25 |
| `nu`, `gamma` | Poisson e peso específico do concreto (kN/m³) | 0,2 e 25 |
| `q_kPa` | carga distribuída em toda a área, positiva para baixo | 0 |
| `pilares` | cargas verticais, `N_kN` positivo para baixo, dentro do contorno | vazio |
| `pilares[].a`, `b` | lados da seção (m), `a` em x e `b` em y antes do giro. Com os dois, a carga vai distribuída nessa área; sem eles, em um ponto, e os picos de momento e cortante dependem da malha | sem seção |
| `pilares[].rot_graus` | giro da seção, anti-horário | 0 |
| `interface` | interface solo-placa sob o radier; a pressão lida nela não serve como pressão de contato | false |
| `escavar` | remove o solo entre o terreno e a base | false (o solo fica) |
| `ligacao_estacas` | `rigida`, `rotulada` ou `livre`; só o radier estaqueado usa | rigida |

`modelo_radier` traz as opções do cálculo; `refino` é o fator de malha na área do radier (1 = sem refino).
`refino_pilares`, opcional, vale só nas áreas dos pilares com seção; sem ele, é automático
(elemento de 1/3 do menor lado do pilar). Os dois vão de 0,03125, o menor fator que o PLAXIS aceita, a 1.
Sem ele, valem `fator_carga`, `passos` e `malha` de `modelo_estacas`.

## Regras de evolução

- Campo novo entra como **opcional** com padrão que mantém o comportamento atual (mesma regra do `plaxis3d-automacao`).
- Mudança que quebre leitura antiga sobe `versao` para 2, e o leitor passa a aceitar as duas.
