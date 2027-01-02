# Changelog

## Próxima versão
- Tabela: as colunas X e Y mostram a coordenada UTM inteira, também em janela estreita.
- Domínio automático com radier e estacas: o fundo fica pelo menos a largura do radier abaixo da ponta, como no programa do radier
  estaqueado. Só com radier, estacas ou sapatas, nada muda.
- Radier com menos de 2,5 m de largura: o fundo automático fica 5 m abaixo da base, como no programa, e não 5 m abaixo do terreno.

## 0.7.0 (2026-12-26)
- Pilar do radier com seção a × b e giro, opcionais: a carga vai distribuída na área do pilar. Vale na lista, por clique e no
  DXF (retângulo dá os lados e o giro; círculo vira quadrado de mesma área).
- Sem a seção, as conferências e a tela de resultado avisam que os picos de momento e cortante dependem da malha.
- Refino próprio sob os pilares; em branco, automático. A tabela mostra os nós na seção de cada pilar e avisa quando a malha ali é grossa.
- Refino só entre 0,03125 e 1: o PLAXIS 3D recusa fatores menores.
- Resultado incompleto do radier aparece como tal, e não como concluído, quando a leitura do Output falha.
- Nota dos picos sob pilar com seção traz o resultado da rodada real com malha muito fina.
- A pressão lida na interface aparece com aviso de que não serve como pressão de contato.

## 0.6.0 (2026-12-25)
- Cada app mostra só a sua fundação, conforme o `window.__MODELADOR__` que o servidor injeta: `estacas`, `sapatas`, `radier`
  ou `radier-estaqueado` (radier e estacas). Sem ele, a página aberta direto continua com todas.
- Arquivo com elementos de outra fundação abre sem eles, com aviso nas conferências.
- App de radier: o modo V move a vista, porque não há elementos para selecionar na planta.

## 0.5.0 (2026-12-22)
- Radier estaqueado: ligação com as estacas na aba Radier; estacas sob o radier não pedem carga própria.
- Pelo APP_RADIER_ESTAQUEADO.bat (repositório `radier-estaqueado`): divisão da carga entre estacas e solo, força normal e
  tabela das estacas, e estacas desenhadas no mapa do radier.

## 0.4.0 (2026-12-22)
- Aba Radier: contorno por retângulo, clique dos vértices ou DXF; pilares colados, por clique ou DXF; escavação e interface.
- Pelo APP_RADIER.bat (repositório `radier`): mapa de recalque e momentos, curva e tabela na mesma tela.

## 0.3.0 (2026-12-21)
- Modelo constitutivo e drenagem por camada: Mohr-Coulomb, Hardening Soil, HS small, Soft Soil, Modified Cam-Clay e
  Linear Elastic.
- Pelo APP_ESTACAS.bat: rodar no PLAXIS 3D e ver curva, força normal e tabela na mesma tela. Nome do projeto editável.

## 0.2.0 (2026-12-21)
- Aba Solo: nível d'água, camadas, perfil desenhado e opções do modelo de estacas, exportados no mesmo JSON.
- Conferências do solo (campos vazios, unidade de E, ponta em camada com q_b = 0).

## 0.1.0 (2026-12-20)
- App web de locação: entrada por coordenadas coladas, DXF (com blocos, unidades e rótulos) e clique com captura.
- Sapatas (L, W, d, cota, rotação) e estacas (D, comprimento, cota do topo), carga e grupo.
- Origem local, domínio sugerido, conferências e exportação JSON (contrato v1) e CSV.
- Leitor Python do contrato, conversor DWG → DXF e .bat de dois cliques.
