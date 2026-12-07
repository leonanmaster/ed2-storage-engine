import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from engine import (
    HEADER_FORMAT,
    HEADER_SIZE,
    UINT64_MAX,
    execute_workload,
    validate_key,
    validate_operation,
    verify_database,
)


class KeyValidationTest(unittest.TestCase):
    def test_accepts_uint64_boundaries(self):
        validate_key(0)
        validate_key(UINT64_MAX)

    def test_rejects_negative_key(self):
        with self.assertRaisesRegex(ValueError, "entre 0"):
            validate_key(-1)

    def test_rejects_key_above_uint64(self):
        with self.assertRaisesRegex(ValueError, "entre 0"):
            validate_key(UINT64_MAX + 1)

    def test_rejects_boolean_float_and_string_keys(self):
        for chave in (True, False, 1.5, "1"):
            with self.subTest(chave=chave):
                with self.assertRaises(ValueError):
                    validate_key(chave)


class OperationValidationTest(unittest.TestCase):
    def test_creates_data_directory_and_database_if_missing(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            pasta_dados = base / "dados" / "engine"
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                json.dumps({"id": 1, "op": "put", "key": 42, "value": "ok"}) + "\n",
                encoding="utf-8",
            )

            execute_workload(pasta_dados, entrada, saida)

            self.assertTrue((pasta_dados / "heap.db").is_file())
            resposta = json.loads(saida.read_text(encoding="utf-8").strip())
            self.assertEqual(resposta, {"id": 1, "status": "ok"})

    def test_rejects_unknown_operation(self):
        with self.assertRaisesRegex(ValueError, "Operação desconhecida"):
            validate_operation({"id": 1, "op": "update", "key": 1})

    def test_verify_operation_does_not_require_key(self):
        validate_operation({"id": 1, "op": "verify"})

    def test_workload_verify_reports_flushed_records(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 42, "value": "ok"}),
                    json.dumps({"id": 2, "op": "verify"}),
                    json.dumps({"id": 3, "op": "delete", "key": 42}),
                    json.dumps({"id": 4, "op": "verify"}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(respostas[1], {"id": 2, "status": "ok"})
            self.assertEqual(respostas[3], {"id": 4, "status": "ok"})

            relatorio = verify_database(base)
            self.assertEqual(relatorio["status"], "ok")
            self.assertEqual(relatorio["records"], 2)
            self.assertEqual(relatorio["valid_records"], 1)
            self.assertEqual(relatorio["tombstones"], 1)

    def test_rejects_invalid_json_value_from_workload(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text('{"id": 1, "op": "put", "key": 1, ', encoding="utf-8")

            execute_workload(base, entrada, saida)

            resposta = json.loads(saida.read_text(encoding="utf-8").strip())
            self.assertEqual(resposta["status"], "error")
            self.assertIn("JSON inválido", resposta["message"])

    def test_valid_put_get_delete_workload(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 42, "value": "ok"}),
                    json.dumps({"id": 2, "op": "get", "key": 42}),
                    json.dumps({"id": 3, "op": "delete", "key": 42}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(respostas[0]["status"], "ok")
            self.assertEqual(respostas[1]["status"], "ok")
            self.assertEqual(respostas[1]["value"], "ok")
            self.assertEqual(respostas[2]["status"], "ok")

    def test_persistence_across_workload_executions_with_update_and_delete(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 42, "value": "original"}),
                    json.dumps({"id": 2, "op": "put", "key": 42, "value": "atualizado"}),
                    json.dumps({"id": 3, "op": "put", "key": 99, "value": "remover"}),
                    json.dumps({"id": 4, "op": "delete", "key": 99}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 5, "op": "get", "key": 42}),
                    json.dumps({"id": 6, "op": "get", "key": 99}),
                ]) + "\n",
                encoding="utf-8",
            )
            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(
                respostas,
                [
                    {"id": 5, "status": "ok", "value": "atualizado"},
                    {"id": 6, "status": "not_found"},
                ],
            )

    def test_reinserts_key_after_delete(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 42, "value": "antigo"}),
                    json.dumps({"id": 2, "op": "delete", "key": 42}),
                    json.dumps({"id": 3, "op": "put", "key": 42, "value": "novo"}),
                    json.dumps({"id": 4, "op": "get", "key": 42}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(respostas[3], {"id": 4, "status": "ok", "value": "novo"})

    def test_binary_tombstone_preserves_matching_user_value_across_runs(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            valor = "__TOMBSTONE__"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 42, "value": valor}),
                    json.dumps({"id": 2, "op": "put", "key": 99, "value": "remover"}),
                    json.dumps({"id": 3, "op": "delete", "key": 99}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            registros = (base / "heap.db").read_bytes()
            is_deleted, chave, tamanho_valor = struct.unpack(
                HEADER_FORMAT, registros[:HEADER_SIZE]
            )
            self.assertEqual((is_deleted, chave, tamanho_valor), (0, 42, len(valor)))
            offset_tombstone = HEADER_SIZE + len(valor.encode("utf-8"))
            is_deleted, chave, tamanho_valor = struct.unpack(
                HEADER_FORMAT,
                registros[offset_tombstone:offset_tombstone + HEADER_SIZE],
            )
            self.assertEqual((is_deleted, chave, tamanho_valor), (0, 99, len("remover")))
            offset_tombstone += HEADER_SIZE + len("remover")
            self.assertEqual(
                struct.unpack(
                    HEADER_FORMAT,
                    registros[offset_tombstone:offset_tombstone + HEADER_SIZE],
                ),
                (1, 99, 0),
            )
            self.assertEqual(verify_database(base)["tombstones"], 1)

            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 4, "op": "get", "key": 42}),
                    json.dumps({"id": 5, "op": "get", "key": 99}),
                ]) + "\n",
                encoding="utf-8",
            )
            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(respostas[0], {"id": 4, "status": "ok", "value": valor})
            self.assertEqual(respostas[1], {"id": 5, "status": "not_found"})

    def test_verify_jsonl_detects_truncated_record(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 42, "value": "valor"}),
                    json.dumps({"id": 2, "op": "verify"}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            resposta = json.loads(saida.read_text(encoding="utf-8").splitlines()[1])
            self.assertEqual(resposta["status"], "ok")

            arquivo_banco = base / "heap.db"
            arquivo_banco.write_bytes(arquivo_banco.read_bytes()[:-1])
            relatorio = verify_database(base)

            self.assertEqual(relatorio["status"], "error")
            self.assertTrue(any("truncado" in erro for erro in relatorio["errors"]))

    def test_verify_rejects_tombstone_with_payload(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            (base / "heap.db").write_bytes(struct.pack(HEADER_FORMAT, 1, 42, 1) + b"x")

            relatorio = verify_database(base)

            self.assertEqual(relatorio["status"], "error")
            self.assertTrue(any("tombstone com payload" in erro for erro in relatorio["errors"]))

    def test_ignores_blank_lines_in_workload(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n"
                + json.dumps({"id": 1, "op": "put", "key": 7, "value": "x"})
                + "\n   \n"
                + json.dumps({"id": 2, "op": "get", "key": 7})
                + "\n\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(
                respostas,
                [
                    {"id": 1, "status": "ok"},
                    {"id": 2, "status": "ok", "value": "x"},
                ],
            )

    def test_creates_output_parent_directory_if_missing(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "subpasta" / "resultados" / "saida.jsonl"
            entrada.write_text(
                json.dumps({"id": 1, "op": "put", "key": 1, "value": "ok"}) + "\n",
                encoding="utf-8",
            )

            execute_workload(base / "dados", entrada, saida)

            self.assertTrue(saida.is_file())
            self.assertEqual(
                json.loads(saida.read_text(encoding="utf-8").strip()),
                {"id": 1, "status": "ok"},
            )

    def test_error_responses_use_message_field(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": -5, "value": "x"}),
                    json.dumps({"id": 2, "op": "invalida", "key": 1}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            for resposta in respostas:
                self.assertEqual(resposta["status"], "error")
                self.assertIn("message", resposta)
                self.assertIsInstance(resposta["message"], str)
                self.assertNotIn("error", resposta)

    def test_variable_size_and_utf8_multibyte_values_persist_across_runs(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            valor_vazio = ""
            valor_utf8 = "olá, ação, café 🚀 日本語"
            valor_grande = "A" * (256 * 1024)

            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 1, "value": valor_vazio}),
                    json.dumps({"id": 2, "op": "put", "key": 2, "value": valor_utf8}, ensure_ascii=False),
                    json.dumps({"id": 3, "op": "put", "key": 3, "value": valor_grande}),
                    json.dumps({"id": 4, "op": "verify"}),
                ]) + "\n",
                encoding="utf-8",
            )
            execute_workload(base, entrada, saida)

            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 5, "op": "get", "key": 1}),
                    json.dumps({"id": 6, "op": "get", "key": 2}),
                    json.dumps({"id": 7, "op": "get", "key": 3}),
                    json.dumps({"id": 8, "op": "verify"}),
                ]) + "\n",
                encoding="utf-8",
            )
            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(respostas[0], {"id": 5, "status": "ok", "value": valor_vazio})
            self.assertEqual(respostas[1], {"id": 6, "status": "ok", "value": valor_utf8})
            self.assertEqual(respostas[2], {"id": 7, "status": "ok", "value": valor_grande})
            self.assertEqual(respostas[3], {"id": 8, "status": "ok"})

    def test_uint64_boundary_keys_persist_across_runs(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 0, "value": "minimo"}),
                    json.dumps({"id": 2, "op": "put", "key": UINT64_MAX, "value": "maximo"}),
                ]) + "\n",
                encoding="utf-8",
            )
            execute_workload(base, entrada, saida)

            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 3, "op": "get", "key": 0}),
                    json.dumps({"id": 4, "op": "get", "key": UINT64_MAX}),
                    json.dumps({"id": 5, "op": "delete", "key": UINT64_MAX}),
                    json.dumps({"id": 6, "op": "get", "key": UINT64_MAX}),
                ]) + "\n",
                encoding="utf-8",
            )
            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(
                respostas,
                [
                    {"id": 3, "status": "ok", "value": "minimo"},
                    {"id": 4, "status": "ok", "value": "maximo"},
                    {"id": 5, "status": "ok"},
                    {"id": 6, "status": "not_found"},
                ],
            )

    def test_delete_missing_and_repeated_delete_return_not_found(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "delete", "key": 999}),
                    json.dumps({"id": 2, "op": "put", "key": 10, "value": "v1"}),
                    json.dumps({"id": 3, "op": "delete", "key": 10}),
                    json.dumps({"id": 4, "op": "delete", "key": 10}),
                    json.dumps({"id": 5, "op": "verify"}),
                ]) + "\n",
                encoding="utf-8",
            )

            execute_workload(base, entrada, saida)

            respostas = [json.loads(linha) for linha in saida.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(
                respostas,
                [
                    {"id": 1, "status": "not_found"},
                    {"id": 2, "status": "ok"},
                    {"id": 3, "status": "ok"},
                    {"id": 4, "status": "not_found"},
                    {"id": 5, "status": "ok"},
                ],
            )

    def test_cli_init_run_verify_and_describe(self):
        script = SRC_DIR / "engine.py"
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            pasta_dados = base / "dados"
            entrada = base / "entrada.jsonl"
            saida = base / "out" / "saida.jsonl"
            entrada.write_text(
                "\n".join([
                    json.dumps({"id": 1, "op": "put", "key": 5, "value": "cli"}),
                    json.dumps({"id": 2, "op": "get", "key": 5}),
                    json.dumps({"id": 3, "op": "verify"}),
                ]) + "\n",
                encoding="utf-8",
            )

            r_init = subprocess.run(
                [sys.executable, str(script), "init", "--data-dir", str(pasta_dados)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_init.returncode, 0)
            self.assertTrue((pasta_dados / "heap.db").is_file())

            r_run = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "run",
                    "--data-dir",
                    str(pasta_dados),
                    "--input",
                    str(entrada),
                    "--output",
                    str(saida),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_run.returncode, 0)

            r_verify = subprocess.run(
                [sys.executable, str(script), "verify", "--data-dir", str(pasta_dados)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_verify.returncode, 0)
            self.assertIn("Status: OK", r_verify.stdout)

            r_describe = subprocess.run(
                [sys.executable, str(script), "describe"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_describe.returncode, 0)
            self.assertIn("verify", r_describe.stdout)


if __name__ == "__main__":
    unittest.main()
