# Radier estaqueado no PLAXIS 3D · em desenvolvimento

Ainda **não monta o modelo no PLAXIS**: espera a definição do radier (pasta `radier/`). Por enquanto há só as contas,
em `radier_estaqueado3d/contas.py`: estacas sob cada radier, ajuste do topo ao plano da placa e divisão da carga entre
estacas e solo.

As pastas `estacas` e `radier-estaqueado` precisam ficar lado a lado, porque esta usa o código da primeira.

Teste, sem PLAXIS: `python testes/teste_contas.py`.
