# ED2 - Persistent Storage Engine

Mecanismo simples de armazenamento persistente de chave-valor, desenvolvido para o Trabalho Semestral de Estrutura de Dados II. O programa processa workloads em JSON Lines (JSONL) e mantém os dados em arquivos próprios, sem depender de um SGBD ou storage engine externo.

## Pré-requisitos

- Python 3.x.
- Bash em ambiente Linux para executar `run.sh`.
- Nenhuma biblioteca Python externa: o engine e os testes usam apenas a biblioteca padrão.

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

As chaves são inteiros sem sinal de 64 bits. Valores de `put` são strings. `verify` não requer chave e inclui métricas do arquivo na resposta.

## Executar um workload

Na raiz do repositório, use o comando abaixo em Linux:

```bash
./run.sh --data-dir CAMINHO --input CAMINHO --output CAMINHO
```

Exemplo:

```bash
./run.sh --data-dir ./dados --input ./workload.jsonl --output ./respostas.jsonl
```

O diretório de dados e `heap.db` são criados automaticamente quando ainda não existem. O script localiza `engine.py` a partir do seu próprio diretório, portanto pode ser chamado de outro diretório de trabalho, desde que os caminhos dos argumentos sejam apropriados para o diretório atual.

## Verificar integridade

Para verificar o banco no modo de linha de comando:

```bash
python3 engine.py verify --data-dir CAMINHO
```

Também é possível incluir `{"id": 1, "op": "verify"}` em um workload JSONL. A resposta contém `id`, `status`, `records`, `valid_records` e `tombstones`; quando há erro, inclui também `errors`.

O verificador examina os registros sequencialmente e identifica cabeçalhos incompletos, payloads truncados, flags desconhecidas, tombstones com payload e valores ativos que não sejam UTF-8 válido. Um banco ausente é reportado como erro.

## Executar os testes

Na raiz do repositório:

```bash
python3 -m unittest -v test_engine.py
```

Os testes cobrem validação de chaves e operações, criação automática dos arquivos, operações básicas, persistência entre execuções, atualização, exclusão, reinserção, valores de tamanho variável, tombstones binários, `verify` e detecção de truncamento.
