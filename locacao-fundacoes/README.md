# Locação de Fundações → PLAXIS 3D

App web (um único `index.html`, sem instalação) para posicionar **sapatas** e **estacas** em planta e
exportar a locação num JSON (contrato v1) que o app de modelagem no PLAXIS 3D vai ler.

Três formas de entrada, que podem ser misturadas:

1. **Coordenadas**: cole do Excel ou CSV (com ou sem cabeçalho, vírgula decimal aceita).
2. **Desenho DXF**: o app lê o DXF no próprio navegador, mostra a planta e detecta os elementos por camada (layer):
   círculos → estacas (D = 2r), polilinhas fechadas retangulares → sapatas (L, W e rotação), blocos/pontos → elementos
   com dimensões padrão, textos → nomes. Lê blocos (INSERT, inclusive escalados e girados) e detecta a unidade pelo
   `$INSUNITS` (ou por palpite, editável).
   **DWG**: o navegador não lê; use *Salvar como DXF* no AutoCAD ou `python/dwg_para_dxf.bat` (ODA File Converter, gratuito).
3. **Clique na planta**: modos Sapata (S) e Estaca (E), com captura na grade e no DXF (centro de círculo e de
   retângulo, inserção de bloco, vértices). Também gera arranjos retangulares (grupos de estacas).

A aba **Solo** recebe o nível d'água e as camadas (seis modelos constitutivos, de Mohr-Coulomb a HS small, com q_s e q_b para estacas), desenha o
perfil com as estacas e guarda as opções do modelo (fck, bloco, malha, passos). Tudo sai no mesmo JSON.

Inclui tabela editável, desfazer/refazer, origem local (evita coordenadas UTM no PLAXIS), domínio sugerido e
conferências (nomes repetidos, sapatas sobrepostas, estacas a menos de 2,5 D entre eixos).

## Estrutura

| Caminho | O que é |
|---|---|
| `index.html` | O app (abra no Chrome; `python/abrir_app.bat` abre direto) |
| `CONTRATO.md` | Formato do JSON trocado com o modelador do PLAXIS 3D |
| `python/locacao_plaxis3d.py` | Leitor e validador do contrato (sem PLAXIS): devolve `Sapata` e `Estaca` em coordenadas locais |
| `python/resumo_locacao.bat` | Arraste o JSON sobre ele para ver o resumo e os avisos |
| `python/dwg_para_dxf.py` / `.bat` | Converte DWG em DXF pelo ODA File Converter (via `ezdxf.addons.odafc`) |
| `python/instalar_dependencias.bat` | `pip install ezdxf` (só para DWG) |
| `exemplos/` | DXF de teste (cm, coordenadas UTM, blocos, sapata girada, pilar dentro de sapata) e JSON gerado |
| `tests/` | `smoke.py` (navegador, por Playwright) e `test_leitor.py` (leitor Python) |

## Integração com o PLAXIS 3D

Este app **não** fala com o PLAXIS: ele exporta o JSON do contrato v1 (`<projeto>_plaxis3d.json`).

- **Direto pela tela:** aberto pelo `APP_ESTACAS.bat` do modelador, o app ganha o botão **Rodar no PLAXIS 3D** e mostra
  os resultados.
- **Estacas, pelo arquivo:** o modelador `estacas/` do repositório `plaxis3d-automacao` já lê esse JSON. Arraste o arquivo sobre
  `windows\RODAR_CASO_JSON.bat` do modelador (ou `CONFERIR_CASO_JSON.bat`, que não abre o PLAXIS). O solo e as
  opções da aba Solo vão junto. Sem solo, o modelador se recusa a calcular. Ainda não rodou no PLAXIS real.
- **Sapatas:** ainda sem modelador que leia o contrato; o modelador de estacas as ignora e avisa.

Em Python:

```python
from locacao_plaxis3d import carregar
loc = carregar("obra_plaxis3d.json")   # loc.sapatas, loc.estacas, loc.dominio_sugerido
```

## Testes

```bash
python3 tests/test_leitor.py
python3 tests/smoke.py        # precisa de playwright e Chrome/Chromium (CHROMIUM_PATH=...)
```

## Limitações conhecidas

- Sapatas desenhadas com 4 LINEs soltas (sem polilinha) não são detectadas; feche como polilinha ou use o clique com captura de vértice.
- Estacas inclinadas e sapatas não retangulares ainda não entram no contrato v1.
- DXF binário não é lido (salve como DXF ASCII). HATCH, DIMENSION e ELLIPSE são ignorados no desenho de fundo.
