import json
import tempfile
import unittest
from pathlib import Path

from engine import UINT64_MAX, execute_workload, validate_key, validate_operation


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
    def test_rejects_unknown_operation(self):
        with self.assertRaisesRegex(ValueError, "Operação desconhecida"):
            validate_operation({"id": 1, "op": "update", "key": 1})

    def test_rejects_invalid_json_value_from_workload(self):
        with tempfile.TemporaryDirectory() as diretorio:
            base = Path(diretorio)
            entrada = base / "entrada.jsonl"
            saida = base / "saida.jsonl"
            entrada.write_text('{"id": 1, "op": "put", "key": 1, ', encoding="utf-8")

            execute_workload(base, entrada, saida)

            resposta = json.loads(saida.read_text(encoding="utf-8").strip())
            self.assertEqual(resposta["status"], "error")
            self.assertIn("JSON inválido", resposta["error"])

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


if __name__ == "__main__":
    unittest.main()
