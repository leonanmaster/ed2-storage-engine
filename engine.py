from pathlib import Path
import struct
import json
import argparse
import sys


UINT64_MAX = (1 << 64) - 1
UINT32_MAX = (1 << 32) - 1


def validate_key(key):
    """Valida uma chave antes de qualquer operação ou conversão binária."""
    if isinstance(key, bool) or not isinstance(key, int):
        raise ValueError("A chave deve ser um inteiro entre 0 e 18446744073709551615.")
    if key < 0 or key > UINT64_MAX:
        raise ValueError("A chave deve estar entre 0 e 18446744073709551615.")


def validate_operation(operacao):
    """Valida a estrutura e os tipos de uma operação JSON."""
    if not isinstance(operacao, dict):
        raise ValueError("Operação inválida: era esperado um objeto JSON.")

    if "id" not in operacao:
        raise ValueError("Operação inválida: campo 'id' é obrigatório.")

    operacao_nome = operacao.get("op")
    if operacao_nome not in {"put", "get", "delete"}:
        raise ValueError("Operação desconhecida. Use 'put', 'get' ou 'delete'.")

    if "key" not in operacao:
        raise ValueError("Operação inválida: campo 'key' é obrigatório.")

    validate_key(operacao["key"])

    if operacao_nome == "put":
        if "value" not in operacao:
            raise ValueError("Operação put inválida: campo 'value' é obrigatório.")
        valor = operacao["value"]
        if not isinstance(valor, str):
            raise ValueError("O valor da operação put deve ser uma string.")
        try:
            tamanho_valor = len(valor.encode("utf-8"))
        except UnicodeEncodeError:
            raise ValueError("O valor contém caracteres UTF-8 inválidos.")
        if tamanho_valor > UINT32_MAX:
            raise ValueError("O tamanho do valor excede o limite de uint32.")


def verify_database(data_dir):
    """Varre o arquivo heap.db e gera um relatório de integridade estrutural."""
    caminho = Path(data_dir)
    arquivo_banco = caminho / "heap.db"

    relatorio = {
        "file": str(arquivo_banco),
        "status": "ok",
        "size_bytes": 0,
        "records": 0,
        "valid_records": 0,
        "tombstones": 0,
        "duplicate_keys": 0,
        "errors": [],
        "last_offset": 0,
    }

    if not arquivo_banco.exists():
        relatorio["status"] = "error"
        relatorio["errors"].append("Arquivo heap.db não encontrado.")
        return relatorio

    try:
        with open(arquivo_banco, "rb") as f_banco:
            relatorio["size_bytes"] = arquivo_banco.stat().st_size
            chaves_vistas = set()

            while True:
                offset = f_banco.tell()
                if offset >= relatorio["size_bytes"]:
                    break

                cabecalho = f_banco.read(12)
                if len(cabecalho) == 0:
                    break

                if len(cabecalho) < 12:
                    relatorio["status"] = "error"
                    relatorio["errors"].append(
                        f"Registro truncado em offset {offset}: cabeçalho incompleto."
                    )
                    break

                chave, tamanho_valor = struct.unpack(">QI", cabecalho)
                relatorio["records"] += 1
                relatorio["last_offset"] = offset

                payload = f_banco.read(tamanho_valor)
                if len(payload) != tamanho_valor:
                    relatorio["status"] = "error"
                    relatorio["errors"].append(
                        f"Registro truncado em offset {offset}: valor esperado {tamanho_valor}, "
                        f"lidos {len(payload)} bytes."
                    )
                    break

                try:
                    valor = payload.decode("utf-8")
                except UnicodeDecodeError:
                    relatorio["status"] = "error"
                    relatorio["errors"].append(
                        f"Registro inválido em offset {offset}: payload não é UTF-8 válido."
                    )
                    continue

                if chave in chaves_vistas:
                    relatorio["duplicate_keys"] += 1
                else:
                    chaves_vistas.add(chave)

                if valor == "__TOMBSTONE__":
                    relatorio["tombstones"] += 1
                else:
                    relatorio["valid_records"] += 1

    except OSError as exc:
        relatorio["status"] = "error"
        relatorio["errors"].append(f"Erro ao abrir o arquivo: {exc}")

    if relatorio["errors"] and relatorio["status"] != "warning":
        relatorio["status"] = "error"

    return relatorio


def print_verify_report(relatorio):
    print("=== RELATÓRIO DE INTEGRIDADE ===")
    print(f"Arquivo: {relatorio['file']}")
    print(f"Status: {relatorio['status'].upper()}")
    print(f"Tamanho: {relatorio['size_bytes']} bytes")
    print(f"Registros encontrados: {relatorio['records']}")
    print(f"Registros válidos: {relatorio['valid_records']}")
    print(f"Tombstones: {relatorio['tombstones']}")
    print(f"Chaves duplicadas: {relatorio['duplicate_keys']}")
    print(f"Erros detectados: {len(relatorio['errors'])}")

    if relatorio["errors"]:
        print("Detalhes:")
        for erro in relatorio["errors"]:
            print(f"- {erro}")
    else:
        print("Nenhum problema estrutural detectado.")


def execute_workload(data_dir, input_path, output_path):
    """Executa um workload validando entradas antes de empacotar dados."""
    indice = {}
    pasta_dados = Path(data_dir)
    arquivo_banco = pasta_dados / "heap.db"

    if arquivo_banco.exists():
        with open(arquivo_banco, "rb") as f_banco:
            while True:
                offset = f_banco.tell()
                cabecalho = f_banco.read(12)
                if not cabecalho:
                    break
                if len(cabecalho) < 12:
                    raise ValueError("Arquivo heap.db contém um cabeçalho truncado.")
                try:
                    chave, tamanho_valor = struct.unpack(">QI", cabecalho)
                except struct.error as exc:
                    raise ValueError(f"Cabeçalho inválido no heap.db: {exc}")

                valor_bytes = f_banco.read(tamanho_valor)
                if len(valor_bytes) != tamanho_valor:
                    raise ValueError("Arquivo heap.db contém um valor truncado.")
                try:
                    valor = valor_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    raise ValueError("Arquivo heap.db contém um payload inválido.")

                if valor == "__TOMBSTONE__":
                    indice.pop(chave, None)
                else:
                    indice[chave] = offset

    with open(input_path, "r", encoding="utf-8") as arquivo_entrada, \
            open(output_path, "w", encoding="utf-8") as arquivo_saida:
        for numero_linha, linha in enumerate(arquivo_entrada, start=1):
            try:
                operacao = json.loads(linha)
            except json.JSONDecodeError:
                resposta = {
                    "id": None,
                    "status": "error",
                    "error": f"JSON inválido na linha {numero_linha}.",
                }
                arquivo_saida.write(json.dumps(resposta, ensure_ascii=False) + "\n")
                continue

            id_op = operacao.get("id") if isinstance(operacao, dict) else None

            try:
                validate_operation(operacao)
            except ValueError as exc:
                resposta = {"id": id_op, "status": "error", "error": str(exc)}
                arquivo_saida.write(json.dumps(resposta, ensure_ascii=False) + "\n")
                continue

            operacao_nome = operacao["op"]
            chave = operacao["key"]

            if operacao_nome == "put":
                valor_bytes = operacao["value"].encode("utf-8")
                tamanho_valor = len(valor_bytes)
                cabecalho = struct.pack(">QI", chave, tamanho_valor)
                registro_completo = cabecalho + valor_bytes

                with open(arquivo_banco, "ab") as f_banco:
                    offset = f_banco.tell()
                    f_banco.write(registro_completo)
                    indice[chave] = offset

                resposta = {"id": id_op, "status": "ok"}

            elif operacao_nome == "get":
                if chave not in indice:
                    resposta = {"id": id_op, "status": "not_found"}
                else:
                    offset = indice[chave]
                    with open(arquivo_banco, "rb") as f_banco:
                        f_banco.seek(offset)
                        cabecalho = f_banco.read(12)
                        try:
                            _, tamanho_valor = struct.unpack(">QI", cabecalho)
                            valor_bytes = f_banco.read(tamanho_valor)
                            valor = valor_bytes.decode("utf-8")
                        except (struct.error, UnicodeDecodeError):
                            resposta = {"id": id_op, "status": "error", "error": "Falha ao ler o valor persistido."}
                            arquivo_saida.write(json.dumps(resposta, ensure_ascii=False) + "\n")
                            continue
                    resposta = {"id": id_op, "status": "ok", "value": valor}

            else:
                if chave not in indice:
                    resposta = {"id": id_op, "status": "not_found"}
                else:
                    del indice[chave]
                    tombstone_bytes = "__TOMBSTONE__".encode("utf-8")
                    cabecalho = struct.pack(">QI", chave, len(tombstone_bytes))
                    with open(arquivo_banco, "ab") as f_banco:
                        f_banco.write(cabecalho + tombstone_bytes)
                    resposta = {"id": id_op, "status": "ok"}

            arquivo_saida.write(json.dumps(resposta, ensure_ascii=False) + "\n")


def main():
    # Cria o analisador principal
    parser = argparse.ArgumentParser(description="ED2 - Persistent Storage Engine")
    
    # Cria um gerenciador de subcomandos
    subparsers = parser.add_subparsers(dest="command", help="Comandos da engine")
    subparsers.required = True # Obriga o usuário a digitar um comando

    # Configura o comando 'init'
    parser_init = subparsers.add_parser("init", help="Inicializa o diretório de dados")
    parser_init.add_argument("--data-dir", required=True, help="Caminho para os dados")

    # Configura o comando 'run'
    parser_run = subparsers.add_parser("run", help="Executa as operações de leitura/escrita")
    parser_run.add_argument("--data-dir", required=True, help="Caminho para os dados")
    parser_run.add_argument("--input", required=True, help="Arquivo de entrada (JSONL)")
    parser_run.add_argument("--output", required=True, help="Arquivo de saída (JSONL)")

    # Configura o comando 'verify'
    parser_verify = subparsers.add_parser("verify", help="Verifica integridade do banco")
    parser_verify.add_argument("--data-dir", required=True, help="Caminho para os dados")

    # Configura o comando 'describe'
    parser_describe = subparsers.add_parser("describe", help="Mostra informações da engine")

    # Faz a leitura do que foi digitado no terminal
    args = parser.parse_args()

    # Roteamento: direciona para a lógica correta baseada no comando escolhido
    if args.command == "init":
        print(f"[DEBUG] Inicializando engine na pasta: {args.data_dir}")
        caminho = Path(args.data_dir)
        caminho.mkdir(parents=True, exist_ok=True)
        arquivo_banco = caminho / "heap.db"
        arquivo_banco.touch(exist_ok=True)

    elif args.command == "run":
        print(f"[DEBUG] Rodando workload de {args.input} e escrevendo em {args.output}")

        pasta_dados = Path(args.data_dir)
        pasta_dados.mkdir(parents=True, exist_ok=True)
        try:
            execute_workload(args.data_dir, args.input, args.output)
        except (OSError, ValueError) as exc:
            print(f"Erro ao executar workload: {exc}", file=sys.stderr)
            raise SystemExit(1)

    elif args.command == "verify":
        relatorio = verify_database(args.data_dir)
        print_verify_report(relatorio)

        if relatorio["status"] == "error":
            raise SystemExit(1)

    elif args.command == "describe":
        print("=== ED2 Storage Engine ===")
        print("Tipo: Arquivo Heap com índice em memória")
        print("Objetivo: persistência de chave/valor com append-only log")
        print("Operações suportadas: put, get, delete")
        print("Recuperação: reconstrói o índice a partir de heap.db")
        print("Persistência: grava registros em disco em formato binário")
        print("Integridade: suporte a tombstones para exclusões")
        print("Alunos:")
        print("- Leonan Louvem")
        print("- Pedro Duarte")
        print("- Rodrigo Motta")
        print("- Giovane Bahia")

if __name__ == "__main__":
    main()