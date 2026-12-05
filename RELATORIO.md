# Relatório - Persistent Storage Engine

**Disciplina:** Estrutura de Dados II
**Trabalho:** Adaptive Storage Engine Challenge
**Grupo:** [identificação do grupo]
**Integrantes:** [confirmar nomes e composição oficial do grupo]
**Data:** [preencher]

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

Preencher esta seção após executar os dois workloads públicos fornecidos pela disciplina. Não inserir resultados estimados; registrar a execução real e manter o mesmo diretório de dados entre as duas execuções, conforme o roteiro público.

| Workload | Comando/arquivo executado | Resultado funcional | `verify` após execução | Observações |
|---|---|---|---|---|
| Público 1 | [preencher arquivo e comando] | [preencher: operações corretas, erros, reinicialização] | [status; records; valid_records; tombstones] | [preencher] |
| Público 2 | [preencher arquivo e comando; mesmo `--data-dir`] | [preencher: operações corretas, erros, persistência] | [status; records; valid_records; tombstones] | [preencher] |

**Ambiente de teste:** [distribuição/versão Linux, versão do Python e condições relevantes]
**Data da execução:** [preencher]

## 6. Uso de Ferramentas de IA e Contribuição da Equipe

**Uso de IA:** Ferramentas de IA generativa foram utilizadas como apoio à revisão do código, elaboração e ampliação de testes unitários e redação/revisão da documentação. A equipe permanece responsável por validar, compreender e apresentar a solução.

**Divisão de tarefas:** preencher com a participação efetiva de cada integrante. A lista de nomes abaixo deve ser confirmada pela equipe antes da entrega, inclusive quanto à composição oficial do grupo.

| Integrante | Contribuição efetivamente realizada |
|---|---|
| [Nome 1] | [Implementação, testes, documentação ou outra tarefa] |
| [Nome 2] | [Implementação, testes, documentação ou outra tarefa] |
| [Nome 3] | [Implementação, testes, documentação ou outra tarefa] |
