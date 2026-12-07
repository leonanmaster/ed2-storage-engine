# ED2 - Persistent Storage Engine

Mecanismo simples de armazenamento persistente de chave-valor, desenvolvido para o Trabalho Semestral de Estrutura de Dados II. O programa processa workloads em JSON Lines (JSONL) e mantém os dados em arquivos próprios, sem depender de um SGBD ou storage engine externo.

## Integrantes

- Giovane Bahia
- Leonan Louvem
- Pedro Duarte
- Rodrigo Motta

## Pré-requisitos

- **Linguagem:** Python 3.10+
- **Ambiente:** Bash em ambiente Linux para executar `run.sh`.
- **Dependências externas:** nenhuma — o engine e os testes usam apenas a biblioteca padrão do Python (`argparse`, `json`, `pathlib`, `struct`, `sys`, `unittest`).

## Estrutura do projeto

```text
.
├── README.md
├── run.sh
├── src/
│   └── engine.py
├── tests/
│   └── test_engine.py
└── report.pdf
```

## Arquitetura

O engine combina um arquivo heap binário append-only (`heap.db`) com um índice hash em memória (`dict`) que associa cada chave ao offset do registro mais recente no arquivo. `PUT` acrescenta um registro ativo; a atualização de uma chave também acrescenta um novo registro e substitui seu offset no índice. `DELETE` acrescenta um tombstone e remove a chave do índice. O arquivo não precisa caber na memória, embora o índice das chaves ativas seja mantido em RAM.

Cada registro começa com um cabeçalho big-endian de 13 bytes (`>BQI`): flag de exclusão (1 byte), chave `uint64` (8 bytes) e tamanho do payload (4 bytes, `uint32`). Registros ativos (`flag_deleted = 0`) seguem o cabeçalho com um valor UTF-8 de tamanho variável. Registros removidos (`flag_deleted = 1`) têm tamanho zero e nenhum payload.

Ao iniciar cada workload, o programa varre os cabeçalhos do `heap.db`, pula os payloads e reconstrói o índice a partir dos offsets. Valores são lidos e decodificados em UTF-8 quando um `GET` os solicita.

## Formato do workload

O arquivo de entrada é JSONL em UTF-8, com um objeto JSON por linha. Cada operação requer um `id`, que aparece na resposta correspondente. Operações suportadas:

```json
{"id": 1, "op": "put", "key": 91, "value": "abc"}
{"id": 2, "op": "get", "key": 91}
{"id": 3, "op": "delete", "key": 91}
{"id": 4, "op": "verify"}
```

As chaves são inteiros sem sinal de 64 bits (`uint64`). Valores de `put` são strings UTF-8 de tamanho variável. `verify` não requer chave. Linhas em branco na entrada são ignoradas, e qualquer erro gera resposta explícita no formato `{"id": ..., "status": "error", "message": "..."}`.

## Executar um workload

Na raiz do repositório, use o comando abaixo em Linux:

```bash
./run.sh --data-dir CAMINHO --input CAMINHO --output CAMINHO
```

Exemplo:

```bash
./run.sh --data-dir ./dados --input ./workload.jsonl --output ./respostas.jsonl
```

O diretório de dados e `heap.db` são criados automaticamente quando ainda não existem. O script localiza `src/engine.py` a partir do seu próprio diretório, portanto pode ser chamado de outro diretório de trabalho, desde que os caminhos dos argumentos sejam apropriados para o diretório atual.

## Verificar integridade

Para verificar o banco no modo de linha de comando:

```bash
python3 src/engine.py verify --data-dir CAMINHO
```

Também é possível incluir `{"id": 1, "op": "verify"}` em um workload JSONL. Quando o banco está íntegro, a resposta é `{"id": 1, "status": "ok"}`; quando há erro estrutural, a resposta é `{"id": 1, "status": "error", "message": "..."}`.

O verificador examina os registros sequencialmente e identifica cabeçalhos incompletos, payloads truncados, flags desconhecidas, tombstones com payload e valores ativos que não sejam UTF-8 válido. Um banco ausente é reportado como erro.

## Limitações conhecidas

- O arquivo `heap.db` cresce continuamente: versões sobrescritas e tombstones permanecem em disco (não há compactação / *garbage collection*).
- O índice hash das chaves ativas permanece em RAM; embora os valores fiquem apenas em disco, o uso de memória cresce com o número de chaves ativas.
- Não há recuperação automática após falha abrupta (*crash recovery*); o verificador detecta truncamentos e corrupções, mas não reconstrói nem desfaz registros parciais.
- Não há controle de concorrência entre múltiplos processos acessando o mesmo diretório de dados simultaneamente.

## Executar os testes

Na raiz do repositório:

```bash
python3 -m unittest discover -s tests -v
```

Os testes cobrem validação de chaves `uint64` e operações, criação automática dos diretórios e arquivos, operações básicas, persistência entre execuções, atualização, exclusão (incluindo chave inexistente e exclusão repetida), reinserção, valores vazios/UTF-8 multi-byte/grandes, chaves nos limites `0` e `2^64 - 1`, tombstones binários, linhas em branco, respostas de erro com `message`, `verify`, detecção de truncamento e comandos da CLI.
