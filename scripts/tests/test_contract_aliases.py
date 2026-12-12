"""Click puts multiple aliases and a shared value type on one help line."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "gen_grape_cli_contract.py"
SPEC = importlib.util.spec_from_file_location("generator", SCRIPT)
generator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generator)


class TestAliases(unittest.TestCase):
    def test_aliases_share_value_type(self):
        help_text = """Options:
  --token, --grape-api-token, --grape_api_token TEXT
                                  token
  -n, --number INTEGER            count
  --json-out                      machine-readable JSON
  -h, --help                      Show this message and exit.
"""
        with patch.object(generator, "run_cli", return_value=help_text):
            options = generator.parse_help("example")["options"]
        self.assertEqual({k for k, v in options.items() if v["value"]},
                         {"--token", "--grape-api-token", "--grape_api_token", "-n", "--number"})
        self.assertEqual({k for k, v in options.items() if not v["value"]},
                         {"--json-out", "-h", "--help"})
