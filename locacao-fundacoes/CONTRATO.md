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
| Domínio | `dominio_sugerido` é só ponto de partida (folga lateral e profundidade); o modelador decide o final |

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
"solo": { "modelo": "Mohr-Coulomb drenado", "nivel_agua": -3, "camadas": [
  { "nome": "Argila arenosa", "espessura": 6, "gamma_unsat": 17, "gamma_sat": 18, "E": 15000, "nu": 0.3,
    "c": 10, "phi": 25, "psi": 0, "qs": 40, "qb": 0 } ] },
"modelo_estacas": { "fck_MPa": 25, "bloco_espessura": 1, "bloco_folga": 0.15, "fator_carga": 1, "passos": 20, "malha": "medium" }
```

- `nivel_agua` é cota z (negativa abaixo do terreno). Camadas de cima para baixo; a última vai até o fundo do modelo.
- Unidades: m, kN/m³, kPa (kN/m²) e graus. Se `solo` existe, todos os campos são obrigatórios, menos `qs` e `qb`
  (exigidos só pelo modelador de estacas).
- Arquivo sem `solo` continua válido, mas o modelador de estacas não calcula sem um solo informado.

## Regras de evolução

- Campo novo entra como **opcional** com padrão que mantém o comportamento atual (mesma regra do `plaxis3d-automacao`).
- Mudança que quebre leitura antiga sobe `versao` para 2, e o leitor passa a aceitar as duas.
