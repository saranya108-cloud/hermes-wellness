"""Phase 5 integration tests: thin local CLI end-to-end smoke tests with isolated temp DB."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from hermes_wellness.cli.main import main as cli_main


class TestLocalCLI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)
        self.db_path = self.tmp / "cli-test.db"

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _run_cli(self, *args: str) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_main(["--db", str(self.db_path), *args])
        return code, out.getvalue(), err.getvalue()

    def test_end_to_end_cli_workflow_with_synthetic_data(self) -> None:
        # 1. Fresh DB has zero areas
        code, out, _ = self._run_cli("area", "list")
        self.assertEqual(code, 0)
        self.assertIn("No wellness areas configured", out)

        # 2. Add user-defined Migraine episode area with opt-in pain scale + 6h check-in
        code, out, _ = self._run_cli(
            "area",
            "add",
            "Migraine",
            "--pattern",
            "episode",
            "--opt-in-pain-scale",
            "--check-in-minutes",
            "360",
        )
        self.assertEqual(code, 0)
        self.assertIn("Created area 'Migraine'", out)

        # 3. Log migraine episode (without needing optional pain scale)
        code, out, _ = self._run_cli(
            "log",
            "--area",
            "Migraine",
            "--statement",
            "Synthetic migraine started at 10am.",
            "--started-at",
            "2026-11-05T10:00:00+00:00",
        )
        self.assertEqual(code, 0)
        self.assertIn("Saved:", out)
        ep_id = [
            line.split("=", 1)[1].strip()
            for line in out.splitlines()
            if line.startswith("entry_id=")
        ][0]

        # 4. Medication without time -> deterministic clarification (exit code 3)
        code, out, _ = self._run_cli(
            "log",
            "--area",
            "Migraine",
            "--type",
            "medication",
            "--med",
            "MedBeta",
            "--statement",
            "Took MedBeta.",
        )
        self.assertEqual(code, 3)
        self.assertIn("What time did you take MedBeta?", out)

        # 5. Medication with time -> saved cleanly & factual elapsed query works
        code, out, _ = self._run_cli(
            "log",
            "--area",
            "Migraine",
            "--type",
            "medication",
            "--med",
            "MedBeta",
            "--taken-at",
            "2026-11-05T10:15:00+00:00",
            "--statement",
            "Took MedBeta at 10:15am.",
        )
        self.assertEqual(code, 0)

        code, out, _ = self._run_cli("med", "elapsed", "MedBeta")
        self.assertEqual(code, 0)
        self.assertIn("MedBeta: last logged at 2026-11-05T10:15:00+00:00", out)

        # 6. Correct mistaken start time and close episode
        code, out, _ = self._run_cli(
            "entry",
            "correct",
            ep_id,
            "--started-at",
            "2026-11-05T09:30:00+00:00",
            "--reason",
            "Corrected start time",
        )
        self.assertEqual(code, 0)
        self.assertIn("revision #1", out)

        code, out, _ = self._run_cli(
            "episode",
            "close",
            ep_id,
            "--ended-at",
            "2026-11-05T14:30:00+00:00",
            "--precision",
            "exact",
        )
        self.assertEqual(code, 0)
        self.assertIn("Closed Migraine episode", out)

        # 7. Summary & Exports (md, csv, json) with privacy notice
        code, out, _ = self._run_cli("summary")
        self.assertEqual(code, 0)
        self.assertIn("2026-11: 1", out)
        self.assertIn("MedBeta", out)

        for fmt in ("md", "csv", "json"):
            dest = self.tmp / f"export.{fmt}"
            code, out, _ = self._run_cli(
                "export", "--format", fmt, "--output", str(dest)
            )
            self.assertEqual(code, 0)
            self.assertIn("sensitive personal wellness", out.lower())
            self.assertTrue(dest.exists())

        # 8. Soft-delete informs user of hard-delete option; purge removes permanently
        code, out, _ = self._run_cli("entry", "delete", ep_id)
        self.assertEqual(code, 0)
        self.assertIn("hard-delete", out.lower())

        code, out, _ = self._run_cli("entry", "purge", ep_id)
        self.assertEqual(code, 0)
        self.assertIn("Permanently hard-deleted", out)


if __name__ == "__main__":
    unittest.main()
