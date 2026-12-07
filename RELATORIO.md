# Relatório - Persistent Storage Engine

**Disciplina:** Estrutura de Dados II
**Trabalho:** Adaptive Storage Engine Challenge
**Integrantes:** Giovane Bahia, Leonan Louvem, Pedro Duarte e Rodrigo Motta

## 1. Arquitetura e Estruturas de Dados

A solução utiliza um arquivo heap binário append-only (`heap.db`) como armazenamento persistente e um índice hash em memória que mapeia cada chave ao offset do seu registro mais recente. A escolha mantém o formato do armazenamento simples e evita reescrever o arquivo a cada atualização: `PUT` acrescenta um novo registro ao final e atualiza o offset da chave no índice. Uma busca consulta o índice e faz acesso direto ao offset correspondente. A remoção acrescenta um tombstone, preservando a sequência do log e registrando que a versão anterior deixou de estar ativa.

O arquivo é a fonte persistente dos dados; o índice é reconstruído a cada execução. Assim, os valores não precisam ser carregados todos na RAM, embora as chaves ativas e seus offsets precisem permanecer no índice em memória.

## 2. Formato Binário dos Arquivos

Todos os inteiros do cabeçalho são gravados em big-endian. Cada registro começa com um cabeçalho fixo de 13 bytes. Registros ativos são seguidos pelo payload; tombstones não têm payload.

| Campo | Tamanho | Tipo/formato | Significado |
|---|---:|---|---|
| `flag_deleted` | 1 byte | `uint8` (`B`) | `0` para registro ativo; `1` para tombstone |
| `key` | 8 bytes | `uint64` (`Q`) | Chave do par chave-valor |
| `value_size` | 4 bytes | `uint32` (`I`) | Comprimento do payload em bytes |
| `payload` | Variável | UTF-8 | Valor; presente somente em registro ativo |

```text
Registro ativo: [flag_deleted=0: 1B][key: 8B][value_size: 4B][payload UTF-8: value_size bytes]
Tombstone:      [flag_deleted=1: 1B][key: 8B][value_size=0: 4B]
Formato Python: >BQI (13 bytes)
```

O comprimento se refere aos bytes após codificação UTF-8, não à quantidade de caracteres. Um valor pode conter a string literal `"__TOMBSTONE__"`: exclusões são identificadas pela flag, não pelo conteúdo do payload.

## 3. Persistência e Recuperação

No começo de cada `execute_workload`, o índice é reconstruído percorrendo sequencialmente o log. Para cada registro, o engine lê o cabeçalho de 13 bytes e usa o tamanho declarado para avançar sobre o payload com `seek`; os valores não são lidos nem decodificados durante a reconstrução. Registros ativos atualizam o mapeamento `chave -> offset`; tombstones removem a chave do índice. A reconstrução leva tempo linear no número de registros, `O(N)`, e espaço proporcional às chaves ativas armazenadas no índice.

O append preserva versões anteriores. Em uma sobrescrita, a versão nova passa a ser a apontada pelo índice; em uma exclusão, o tombstone invalida a chave. Ao reiniciar, a varredura aplica os registros em ordem e recupera o estado mais recente. Os dados permanecem disponíveis entre execuções normais enquanto o mesmo diretório de dados for reutilizado.

## 4. Limitações Conhecidas

- O log cresce continuamente: versões substituídas e tombstones permanecem no disco. Não há compactação (*garbage collection*).
- O índice hash de chaves ativas fica em RAM; o uso de memória cresce com a quantidade de chaves ativas.
- Não há recuperação após falha abrupta. Uma interrupção durante uma gravação pode deixar um registro parcial; o verificador detecta truncamentos, mas não reconstrói automaticamente o último registro nem desfaz operações.
- O mecanismo mantém um único arquivo de dados e não implementa concorrência entre processos.

## 5. Resultados dos Workloads

Os dois workloads públicos fornecidos pela disciplina foram executados em sequência no ambiente Linux (Ubuntu via WSL2), preservando o mesmo diretório de dados (`--data-dir`) entre os processos, e conferidos pelo verificador oficial (`scripts/check_results.py`).

| Workload | Comando/arquivo executado | Resultado funcional | `verify` após execução | Observações |
|---|---|---|---|---|
| Público 1 | `./run.sh --data-dir ./data-publica --input workloads/public/persistence-setup.jsonl --output setup-results.jsonl` | **`PASS`** (`8 respostas conferidas`): `PUT`, sobrescrita da chave `10`, `GET`, `DELETE` da chave `20`, `GET` após remoção (`not_found`) e `VERIFY` (`ok`). | `Status: OK`; `size_bytes: 67`; `records: 4`; `valid_records: 3`; `tombstones: 1`; `0 erros` | Diretório de dados e `heap.db` criados automaticamente na primeira execução. |
| Público 2 | `./run.sh --data-dir ./data-publica --input workloads/public/persistence-restart.jsonl --output restart-results.jsonl` | **`PASS`** (`5 respostas conferidas`): recuperação de `alfa-v2` (chave `10`), manutenção da exclusão da chave `20` (`not_found`), reinserção da chave `20`, leitura e `VERIFY` (`ok`). | `Status: OK`; `size_bytes: 95`; `records: 5`; `valid_records: 4`; `tombstones: 1`; `0 erros` | Executado em novo processo preservando `./data-publica`; persistência validada integralmente. |

Além dos dois workloads públicos, a suíte automatizada própria (`python3 -m unittest discover -s tests -v`) executou **22 testes unitários em 0,268s** com **100% de aprovação (`OK`)**, cobrindo validação de chaves `uint64` (incluindo limites `0` e `2^64 - 1`), valores vazios, UTF-8 multi-byte, valores grandes (256 KB), tombstones binários, sobrescrita, reinserção, linhas em branco, respostas de erro com campo `message`, detecção de corrupção/truncamento e comandos da CLI.

**Ambiente de teste:** Ubuntu Linux via WSL2 (`Linux 6.6.87.2-microsoft-standard-WSL2 x86_64`), Python 3.12.3, Bash (`run.sh` com quebra de linha LF e permissão de execução).

## 6. Uso de Ferramentas de IA e Contribuição da Equipe

**Uso de IA:** Ferramentas de IA generativa foram utilizadas como apoio à revisão do código, validação do contrato JSONL, ampliação da suíte de testes unitários e redação/revisão da documentação. A equipe validou os testes em ambiente Linux e permanece integralmente responsável pela correção, compreensão e apresentação da solução.

**Divisão de tarefas:**

| Integrante | Contribuição efetivamente realizada |
|---|---|
| Giovane Bahia | Consolidação da arquitetura binária com cabeçalho de 13 bytes e tombstones binários, validações de entrada, script `run.sh`, testes unitários iniciais e estruturação da documentação. |
| Leonan Louvem | Setup inicial do repositório, implementação base da persistência em `heap.db`, operações `PUT`, `DELETE`, recuperação do índice ao reiniciar e estrutura do menu/nomes. |
| Pedro Duarte | Implementação da verificação de integridade dos arquivos (`verify`), evolução do comando `describe`, revisão/integração de *pull requests* e elaboração inicial do `README.md`. |
| Rodrigo Motta | Revisão e testes, ajustes do contrato JSONL (`verify`, erros com `message` e linhas em branco), organização estrutura de entrega (`src/` e `tests/`), execução e ampliação dos testes gerais (unitários e workloads públicos em Linux/WSL2), elaboração do documento final (`README.md` e `report.pdf`) e preparação da apresentação. |
