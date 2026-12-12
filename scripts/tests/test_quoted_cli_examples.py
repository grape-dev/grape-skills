"""Regression tests for fenced commands nested in Markdown blockquotes."""
import unittest

from test_check_grape_cli_drift import run_scan


class TestQuotedCommands(unittest.TestCase):
    def test_continuation_keeps_first_line_and_finds_invalid_flag(self):
        errors = run_scan("Intro\n> ```bash\n> grape issues list \\\n>   --state all\n> ```\n")
        self.assertEqual(len(errors), 1)
        self.assertIn("runbook.md:3:", errors[0])
        self.assertIn("--state", errors[0])

    def test_nested_quote_and_valid_continuation(self):
        self.assertEqual(run_scan("> > ~~~sh\n> > grape issues list \\\n> > --status all\n> > ~~~\n"), [])

    def test_end_of_quote_does_not_swallow_next_example(self):
        errors = run_scan("> ```sh\n> grape issues list --status all\n\n```sh\ngrape issues list --state all\n```\n")
        self.assertEqual(len(errors), 1)
        self.assertIn("runbook.md:5:", errors[0])
