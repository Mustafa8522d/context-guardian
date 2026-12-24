"""Exercise the same entry point used by a checkout and the installed cg command."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cg.py"


class TestCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, source):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
        return path

    def cli(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, str(CLI), *args], cwd=self.root, capture_output=True,
            encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, code, (args, result.stdout, result.stderr))
        return result.stdout

    def test_map_diff_read_and_trim(self):
        self.write("main.py", "def hero_jump():\n    return 12\n")
        self.assertIn("hero_jump", self.cli("map"))
        self.assertIn("main.py", self.cli("diff"))  # Non-git fallback
        self.assertIn("return 12", self.cli("read", "main.py", "hero_jump"))
        output = self.cli("trim", "--", sys.executable, "-c",
                          "import sys; print('ERROR: failure'); sys.exit(17)", code=17)
        self.assertIn("ERROR: failure", output)

    def test_init_status_stats_and_handoff(self):
        self.cli("handoff", code=2)
        self.assertFalse((self.root / ".ai").exists())
        self.cli("init")
        self.assertIn("healthy", json.loads(self.cli("status", "--json")))
        self.assertIsNone(json.loads(self.cli("stats", "--json"))["last_run_log"])
        self.cli("handoff")
        note = self.root / ".ai/HANDOFF.md"
        self.assertEqual(note.read_text(encoding="utf-8"),
                         (ROOT / "references/handoff_template.md").read_text(encoding="utf-8"))
        self.write(".ai/HANDOFF.md", "keep this")
        self.cli("handoff", code=1)
        self.assertEqual(note.read_text(encoding="utf-8"), "keep this")

    def test_exact_qualified_symbol_past_map_preview(self):
        self.write("many.py", "".join(f"def helper{i}(): pass\n" for i in range(10)) +
                   "class First:\n    def fetch(self): return 0\n\n"
                   "class Last:\n    @staticmethod\n    def fetch():\n        return 42\n")
        self.assertNotIn("fetch", self.cli("map"))
        result = json.loads(self.cli("focus", "Last.fetch", "--limit", "1", "--json"))
        self.assertEqual([m["symbol"] for m in result["matches"]], ["Last.fetch"])
        self.assertIn("@staticmethod", result["context"])
        self.assertIn("return 42", result["context"])
        self.assertNotIn("return 0", result["context"])

    def test_utf8_budget_accounts_for_numbering_and_final_newline(self):
        self.write("label.py", "def render_label():\n    return 'مرحبا 🌱'\n")
        text = self.cli("focus", "renderLabel")
        cost = (len(text.encode("utf-8")) + 3) // 4
        result = json.loads(self.cli("focus", "renderLabel", "--budget", str(cost), "--json"))
        self.assertEqual(text, result["context"])
        self.assertEqual(result["estimated_tokens"], cost)
        short = json.loads(self.cli("focus", "renderLabel", "--budget", str(cost - 1),
                                    "--json", code=1))
        self.assertEqual(short["context"], "")
        self.assertEqual(short["over_budget"], 1)

    def test_ignore_nested_rules_caches_binary_and_large_files(self):
        self.write(".cgignore", "private/\n")
        self.write(".gitignore", "*.generated.py\n")
        self.write("server/.cgignore", "buildme.py\n")
        self.write("server/.gitignore", "other.py\n")
        for name in ["private/x.py", "secret.generated.py", ".ai/state.py", "node_modules/y.py",
                     "server/buildme.py", "server/other.py", "bundle.min.js"]:
            self.write(name, "def private_marker(): return 1\n")
        self.write("large.py", "def private_marker(): pass\n" + "#" * 524288)
        self.write("binary.py", "def private_marker(): pass\n\0")
        self.write("client/buildme.py", "def public_marker(): return 2\n")
        result = json.loads(self.cli("focus", "marker", "--json"))
        self.assertEqual(result["scanned_files"], 1)
        self.assertEqual(result["skipped_files"], 2)
        self.assertEqual(result["matches"][0]["path"], "client/buildme.py")
        self.assertNotIn("private_marker", result["context"])
        self.assertFalse((self.root / ".ai/.hook_state.json").exists())

    def test_skip_symlinks(self):
        source = self.write("external/elsewhere.py", "def outside(): pass\n")
        folder = self.root / "app"
        folder.mkdir()
        try:
            (folder / "link.py").symlink_to(source)
        except OSError:
            if sys.platform != "win32":
                raise
            # Windows typically requires extra privileges for symlinks. A directory
            # junction also must be pruned before traversal and needs no elevation.
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
                 "-Path app/link -Target (Resolve-Path external).Path | Out-Null"],
                cwd=self.root, check=True, timeout=20,
            )
            self.assertTrue((folder / "link/elsewhere.py").is_file())
        self.assertEqual(self.cli("focus", "outside", "--path", "app", code=1), "")

    def test_skip_oversized_then_pack_smaller_whole_spans(self):
        self.write("big.py", "def resize_avatar():\n    return '" + "x" * 2000 + "'\n")
        self.write("other.py", "def resize_avatar_preview():\n    return 2\n")
        output = self.cli("focus", "resize_avatar", "--budget", "50")
        self.assertIn("return 2", output)
        self.assertNotIn("big.py", output)
        self.assertLessEqual(len(output.encode("utf-8")), 200)

    def test_multiple_terms_overlap_and_stable_order(self):
        self.write("other.py", "def unrelated(): pass\n")
        self.write("extra.py", "def compiler(): pass\n")
        for name in ["z.py", "b.py"]:
            self.write(name, "class Job:\n    def parse_packet(self): return 0\n")
        output = self.cli("focus", "parse packet compiler")
        self.assertEqual(output, self.cli("focus", "parse packet compiler"))
        self.assertEqual(output.count("def parse_packet"), 2)
        self.assertLess(output.index("b.py"), output.index("z.py"))
        self.assertNotIn("other.py", output)
        self.assertNotIn("extra.py", output)

    def test_invalid_and_unmatched_tasks_are_distinct(self):
        self.cli("focus", "!!!", code=2)
        self.cli("focus", "user", "--budget", "0", code=2)
        self.cli("focus", "user", "--limit", "-1", code=2)
        self.cli("focus", "user", "--path", "absent", code=2)
        self.assertEqual(self.cli("focus", "unmatched", code=1), "")
        self.assertFalse((self.root / ".ai").exists())

    def test_benchmark_languages_and_budget(self):
        output = subprocess.run(
            [sys.executable, str(ROOT / "benchmarks/run.py"), "--json", "--runs", "1"],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=60, check=True,
        )
        report = json.loads(output.stdout)
        fixtures = [row for row in report["rows"] if row["project"] != "scripts/"]
        self.assertEqual(len(fixtures), 5)
        for row in fixtures:
            self.assertEqual(row["rank"], 1, row)
        for row in report["rows"]:
            self.assertLessEqual(row["context_bytes"], 4 * report["budget"])
