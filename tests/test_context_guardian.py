#!/usr/bin/env python3
"""Stdlib unittest suite for context-guardian scripts and repository invariants."""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Iterator, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import cg_doctor  # noqa: E402
import cg_guard_hook  # noqa: E402
import read_symbol  # noqa: E402
import repo_map  # noqa: E402
import trim_log  # noqa: E402


def _clear_readonly_and_retry(func, path: str, _exc) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


@contextmanager
def safe_tempdir() -> Iterator[Path]:
    """Temporary directory helper that safely removes read-only .git files on Windows."""
    tmp = tempfile.mkdtemp()
    try:
        yield Path(tmp)
    finally:
        if sys.version_info >= (3, 12):
            shutil.rmtree(tmp, onexc=_clear_readonly_and_retry)
        else:
            shutil.rmtree(tmp, onerror=_clear_readonly_and_retry)


class TestRepoMap(unittest.TestCase):
    def test_allman_cpp_csharp_and_new_languages_symbols(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cpp_file = root / "actor.cpp"
            cpp_file.write_text(
                "class ForwardDecl;\n\n"
                "struct Vec3\n{\n    float x, y, z;\n};\n\n"
                "class GameActor\n{\npublic:\n"
                "    virtual void Tick(float dt) const override\n    {\n"
                "        if (dt > 0.0f)\n        {\n            step(dt);\n        }\n"
                "    }\n};\n\n"
                "void GameActor::Reset()\n{\n}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(cpp_file),
                ["cls Vec3:3", "cls GameActor:8", "fn Tick:11", "fn GameActor::Reset:20"],
            )

            cs_file = root / "PlayerController.cs"
            cs_file.write_text(
                "public class PlayerController : MonoBehaviour\n"
                "{\n"
                "    void Awake()\n"
                "    {\n"
                "        if (enabled)\n"
                "        {\n"
                "            Init();\n"
                "        }\n"
                "    }\n\n"
                "    public async Task<bool> MoveAsync(int speed)\n"
                "    {\n"
                "        return true;\n"
                "    }\n\n"
                "    public int Double(int x) => x * 2;\n"
                "    public int GetCount() { return 1; }\n"
                "}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(cs_file),
                [
                    "cls PlayerController:1",
                    "fn Awake:3",
                    "fn MoveAsync:11",
                    "fn Double:16",
                    "fn GetCount:17",
                ],
            )

            java_file = root / "Repo.java"
            java_file.write_text(
                "public class Repo {\n"
                "    public int size() { return 0; }\n"
                "    public void refresh()\n"
                "    {\n"
                "    }\n"
                "}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(java_file),
                ["cls Repo:1", "fn size:2", "fn refresh:3"],
            )

            kt_file = root / "Service.kt"
            kt_file.write_text(
                "data class User(val id: String)\n"
                "suspend fun fetchUser(id: String): User {\n    return User(id)\n}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(kt_file),
                ["cls User:1", "fn fetchUser:2"],
            )

            proto_file = root / "api.proto"
            proto_file.write_text(
                "message PingRequest {}\nservice Health {\n  rpc Check (PingRequest) returns (PingRequest);\n}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(proto_file),
                ["msg PingRequest:1", "msg Health:2", "rpc Check:3"],
            )

    def test_gitignore_cgignore_and_truncation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text(
                "# Ignore generated & logs except important.log\n"
                "generated_dir/\n"
                "*.secret\n"
                "*.customlog\n"
                "!keep.customlog\n",
                encoding="utf-8",
            )
            (root / ".cgignore").write_text("scratch_notes.md\n", encoding="utf-8")

            (root / "generated_dir").mkdir()
            (root / "generated_dir" / "gen.py").write_text("def x(): pass\n", encoding="utf-8")
            (root / "a.secret").write_text("hidden\n", encoding="utf-8")
            (root / "drop.customlog").write_text("noise\n", encoding="utf-8")
            (root / "keep.customlog").write_text("important\n", encoding="utf-8")
            (root / "scratch_notes.md").write_text("skip me\n", encoding="utf-8")
            (root / "app.min.js").write_text("minified\n", encoding="utf-8")
            (root / "main.py").write_text("def run():\n    pass\n", encoding="utf-8")
            (root / "sub_unvisited").mkdir()
            (root / "sub_unvisited" / "more.py").write_text("x = 1\n", encoding="utf-8")

            lines, shown, total, _ = repo_map.walk_tree(root, max_depth=3, max_files=80, include_symbols=True)
            joined = "\n".join(lines)
            self.assertIn("main.py  [fn run:1]", joined)
            self.assertIn("keep.customlog", joined)
            self.assertNotIn("generated_dir", joined)
            self.assertNotIn("a.secret", joined)
            self.assertNotIn("drop.customlog", joined)
            self.assertNotIn("scratch_notes.md", joined)
            self.assertNotIn("app.min.js", joined)
            self.assertEqual((shown, total), (5, 5))

            trunc_lines, _, _, truncated = repo_map.walk_tree(root, max_depth=3, max_files=1, include_symbols=False)
            self.assertTrue(truncated)
            self.assertIn("  sub_unvisited/ ...", trunc_lines)

    def test_changed_flag_subdir_collision_and_cgignore_dir(self) -> None:
        with safe_tempdir() as top:
            tmp = str(top)
            subprocess.run(["git", "init"], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp, capture_output=True, check=True)

            # Root .cgignore (NOT .gitignore, so git ls-files returns these files and
            # IgnoreMatcher itself must prove base_dir anchoring for both rules)
            (top / ".cgignore").write_text(
                "/cache/\n"
                "packages/app/generated/\n",
                encoding="utf-8",
            )
            # Root README.md committed so it could collide with untracked subdir/README.md
            (top / "README.md").write_text("# Root\n", encoding="utf-8")
            sub = top / "packages" / "app"
            sub.mkdir(parents=True)
            tracked = sub / "service.py"
            tracked.write_text("def v1():\n    return 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=tmp, capture_output=True, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, capture_output=True, check=True)

            # Add subdir .cgignore ignoring scratch/ directory + root-anchored generated/ + non-ignored sub/cache/
            (sub / ".cgignore").write_text("scratch/\n", encoding="utf-8")
            (sub / "scratch").mkdir()
            (sub / "scratch" / "ignored.py").write_text("def nope(): pass\n", encoding="utf-8")
            (sub / "generated").mkdir()
            (sub / "generated" / "gen.py").write_text("def gen(): pass\n", encoding="utf-8")
            (sub / "cache").mkdir()
            (sub / "cache" / "local_cache.py").write_text("def cached(): pass\n", encoding="utf-8")

            # Colliding untracked README.md inside subdir + modified tracked file
            (sub / "README.md").write_text("# Sub App\n", encoding="utf-8")
            tracked.write_text("def v2():\n    return 2\n", encoding="utf-8")

            res = repo_map.collect_changed_files(sub, max_files=80, include_symbols=True)
            self.assertIsNotNone(res)
            lines, shown, total = res
            joined = "\n".join(lines)
            # Expect: .cgignore, cache/local_cache.py, README.md, service.py (NOT scratch/ or generated/)
            self.assertEqual((shown, total), (4, 4))
            self.assertIn("README.md", joined)
            self.assertIn("cache/local_cache.py  [fn cached:1]", joined)
            self.assertIn("service.py  [fn v2:1]", joined)
            self.assertNotIn("scratch", joined)
            self.assertNotIn("generated", joined)

            # Also verify walk_tree on sub inherits root .cgignore via extra_roots=[top]
            matcher = repo_map.IgnoreMatcher(sub, extra_roots=[top])
            tree_lines, _, _, _ = repo_map.walk_tree(sub, max_depth=3, max_files=80, include_symbols=False, matcher=matcher)
            tree_joined = "\n".join(tree_lines)
            self.assertIn("local_cache.py", tree_joined)
            self.assertNotIn("generated", tree_joined)
            self.assertNotIn("scratch", tree_joined)

    def test_multiline_signatures_cpp_csharp_java_and_call_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cpp_file = root / "combat.cpp"
            cpp_file.write_text(
                "// Leading comment\n"
                "void GameActor::ApplyDamage(\n"
                "    float amount,\n"
                "    const DamageInfo& info\n"
                ") const override\n"
                "{\n"
                "    log_error(\n"
                "        amount,\n"
                "        info.source\n"
                "    );\n"
                "    logger.info(\n"
                "        amount,\n"
                "        info.kind\n"
                "    );\n"
                "}\n\n"
                "bool UCombatSystem::SpawnProjectile(\n"
                "    int width, // in px\n"
                "    int height, // in px\n"
                "    float speed,\n"
                "    float gravity,\n"
                '    const char* endpoint = "https://example.com",\n'
                "    bool bReplicate = true\n"
                ")\n"
                "{\n"
                "    return true;\n"
                "}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(cpp_file),
                ["fn GameActor::ApplyDamage:2", "fn UCombatSystem::SpawnProjectile:17"],
            )

            cs_file = root / "OrderProcessor.cs"
            cs_file.write_text(
                "public class OrderProcessor\n"
                "{\n"
                "    public async Task<bool> ProcessOrderAsync(\n"
                "        string orderId,\n"
                "        CancellationToken ct\n"
                "    )\n"
                "    {\n"
                "        logger.LogError(\n"
                "            orderId,\n"
                "            ct\n"
                "        );\n"
                "        return true;\n"
                "    }\n"
                "}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(cs_file),
                ["cls OrderProcessor:1", "fn ProcessOrderAsync:3"],
            )

            java_file = root / "UserRepository.java"
            java_file.write_text(
                "public class UserRepository {\n"
                "    public List<User> findUsers(\n"
                "        String orgId,\n"
                "        int limit\n"
                "    ) throws IOException {\n"
                "        log_error(\n"
                "            orgId,\n"
                "            limit\n"
                "        );\n"
                "        return List.of();\n"
                "    }\n"
                "}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                repo_map.extract_symbols(java_file),
                ["cls UserRepository:1", "fn findUsers:2"],
            )


class TestTrimLog(unittest.TestCase):
    def test_critical_and_summary_classification(self) -> None:
        self.assertFalse(trim_log.is_critical_line("0 errors, 0 warnings"))
        self.assertFalse(trim_log.is_critical_line("0 failed, errors: 0"))
        self.assertFalse(trim_log.is_critical_line("Compiling ErrorHandler.cpp"))
        self.assertFalse(trim_log.is_critical_line("Total: 12 passed"))
        self.assertTrue(trim_log.is_critical_line("ERROR: undefined reference to Foo::Bar()"))
        self.assertTrue(trim_log.is_critical_line("0 errors, 1 failed"))
        self.assertTrue(trim_log.is_critical_line("0 failed, errors: 3"))
        self.assertIsNotNone(trim_log.SUMMARY_RE.search("Total: 5"))
        self.assertIsNotNone(trim_log.SUMMARY_RE.search("   ok   pkg/service 0.14s"))

    def test_consecutive_and_scattered_warning_dedup(self) -> None:
        raw = [
            "\x1b[33mwarning: deprecated header included\x1b[0m",
            "warning: deprecated header included",
            "info: compiling unit 1",
            "warning: deprecated header included",
        ]
        processed, collapsed = trim_log.preprocess_lines(raw)
        self.assertEqual(collapsed, 2)
        self.assertEqual(processed[0], "warning: deprecated header included  (seen 3x)")
        self.assertNotIn("repeated", processed[0])
        self.assertEqual(len(processed), 2)

    def test_wrapped_command_preserves_exit_code_and_strict_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_log = Path(tmp) / ".ai" / "last_run.log"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = trim_log.main(
                    [
                        "--max-lines",
                        "8",
                        "--save-raw",
                        str(raw_log),
                        "--",
                        sys.executable,
                        "-c",
                        (
                            "import sys\n"
                            "for i in range(30): print(f'line {i}')\n"
                            "sys.stderr.write('ERROR: boom\\n')\n"
                            "sys.exit(42)\n"
                        ),
                    ]
                )
            out_lines = buf.getvalue().splitlines()
            self.assertEqual(rc, 42)
            self.assertLessEqual(len(out_lines), 8)
            self.assertTrue(any("ERROR: boom" in ln for ln in out_lines))
            self.assertTrue(any("(cap=8)" in ln for ln in out_lines))
            self.assertIn("command exited with code 42", out_lines[-1])
            self.assertTrue(raw_log.is_file())

    def test_python_traceback_kept_intact(self) -> None:
        head = [f"startup log {i}" for i in range(1, 20)]
        trace = [
            "Traceback (most recent call last):",
            '  File "app.py", line 40, in main',
            "    run_pipeline()",
            '  File "pipeline.py", line 18, in run_pipeline',
            "    step_one()",
            '  File "steps.py", line 9, in step_one',
            "    parse_payload(raw)",
            '  File "parser.py", line 22, in parse_payload',
            "    return int(raw)",
            "           ^^^^^^^^",
            "ValueError: invalid literal for int() with base 10: 'abc'",
            "    extra detail about payload",
        ]
        tail = [f"cleanup log {i}" for i in range(1, 35)]
        raw = head + trace + tail

        processed, collapsed = trim_log.preprocess_lines(raw)
        grouped, trace_omitted, trace_indices = trim_log.group_trace_blocks(processed)
        self.assertEqual(trace_omitted, 0)
        kept, crit = trim_log.select_indices(grouped, max_lines=120, trace_indices=trace_indices)
        out = trim_log.render_output(grouped, kept, crit, collapsed + trace_omitted, max_lines=120)
        joined = "\n".join(out)
        # Every single line of the 12-line traceback (including middle frames) must survive
        for ln in trace:
            self.assertIn(ln, joined)

    def test_deep_java_stack_trace_capped_preserving_entry_and_root_cause(self) -> None:
        head = [f"boot {i}" for i in range(1, 15)]
        java_trace = ["java.lang.RuntimeException: Request failed"] + [
            f"\tat com.example.Service.frame{i}(Service.java:{100 + i})"
            for i in range(1, 46)
        ] + [
            "Caused by: java.sql.SQLException: Connection refused",
            "\tat com.example.DbPool.connect(DbPool.java:55)",
            "\tat com.example.DbPool.borrow(DbPool.java:32)",
            "\t... 43 more",
        ]
        tail = [f"shutdown {i}" for i in range(1, 30)]
        raw = head + java_trace + tail

        processed, collapsed = trim_log.preprocess_lines(raw)
        grouped, trace_omitted, trace_indices = trim_log.group_trace_blocks(processed)
        # 50 total lines in trace -> keep first 10 + 1 marker + last 14 = 25 exact lines (26 omitted)
        self.assertEqual(trace_omitted, len(java_trace) - 24)
        self.assertEqual(len(trace_indices), 25)

        kept, crit = trim_log.select_indices(grouped, max_lines=120, trace_indices=trace_indices)
        out = trim_log.render_output(grouped, kept, crit, collapsed + trace_omitted, max_lines=120)
        joined = "\n".join(out)
        self.assertIn("java.lang.RuntimeException: Request failed", joined)
        self.assertIn("Service.frame9(Service.java:109)", joined)
        self.assertNotIn("Service.frame20(Service.java:120)", joined)
        self.assertIn("[... 26 stack/error lines omitted; see --save-raw log ...]", joined)
        self.assertIn("Caused by: java.sql.SQLException: Connection refused", joined)
        self.assertIn("DbPool.connect(DbPool.java:55)", joined)

    def test_multiline_rust_compiler_diagnostic_span_preserved(self) -> None:
        head = [f"Compiling crate_{i} v0.1.0" for i in range(1, 15)]
        rust_diag = [
            "error[E0308]: mismatched types",
            "  --> src/main.rs:14:20",
            "   |",
            "14 |     let count: i32 = fetch_name();",
            "   |                ---   ^^^^^^^^^^^^ expected `i32`, found `String`",
            "   |                |",
            "   |                expected due to this",
            "   |",
            "   = note: consider parsing the string with `.parse::<i32>()`",
            "   = help: try `fetch_name().len() as i32`",
        ]
        tail = [f"post log {i}" for i in range(1, 30)]
        raw = head + rust_diag + tail

        processed, collapsed = trim_log.preprocess_lines(raw)
        grouped, trace_omitted, trace_indices = trim_log.group_trace_blocks(processed)
        self.assertEqual(trace_omitted, 0)
        self.assertEqual(len(trace_indices), len(rust_diag))

        kept, crit = trim_log.select_indices(grouped, max_lines=120, trace_indices=trace_indices)
        out = trim_log.render_output(grouped, kept, crit, collapsed + trace_omitted, max_lines=120)
        joined = "\n".join(out)
        for ln in rust_diag:
            self.assertIn(ln, joined)


class TestReadSymbol(unittest.TestCase):
    def test_python_ast_with_decorators_and_qualified_methods(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            py_file = Path(tmp) / "service.py"
            py_file.write_text(
                "import os\n\n"
                "# Leading comment for class\n"
                "class AuthService:\n"
                "    @staticmethod\n"
                "    def verify_token(token: str) -> bool:\n"
                "        return bool(token)\n\n"
                "    def other(self) -> None:\n"
                "        pass\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = read_symbol.main([str(py_file), "AuthService.verify_token"])
            out = buf.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("(AuthService.verify_token)", out)
            self.assertIn("@staticmethod", out)
            self.assertNotIn("def other", out)

    def test_rust_lifetimes_and_cpp14_digit_separators(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rs_file = Path(tmp) / "lib.rs"
            rs_file.write_text(
                "pub fn pick<'a, 'b, 'c>(x: &'a str, _y: &'b str, _z: &'static str) -> &'a str {\n"
                "    let brace_char = '}';\n"
                "    x\n"
                "}\n\n"
                "pub fn trailing_fn() -> i32 {\n"
                "    99\n"
                "}\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = read_symbol.main([str(rs_file), "pick"])
            out = buf.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("let brace_char = '}';", out)
            self.assertNotIn("trailing_fn", out)

            cpp_file = Path(tmp) / "math.cpp"
            cpp_file.write_text(
                "int computeBudget()\n"
                "{\n"
                "    int cap = 1'000'000;\n"
                "    char ch = '}';\n"
                "    return cap;\n"
                "}\n\n"
                "int nextFunc() { return 0; }\n",
                encoding="utf-8",
            )
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = read_symbol.main([str(cpp_file), "computeBudget"])
            out2 = buf2.getvalue()
            self.assertEqual(rc2, 0)
            self.assertIn("1'000'000", out2)
            self.assertNotIn("nextFunc", out2)

    def test_cpp_destructors_nested_types_and_header_prototypes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cpp_file = Path(tmp) / "actor.hpp"
            cpp_file.write_text(
                "class GameActor\n"
                "{\n"
                "public:\n"
                "    struct InnerCache { int count; };\n"
                "    enum Mode { Idle, Active };\n"
                "    virtual ~GameActor()\n"
                "    {\n"
                "        cleanup();\n"
                "    }\n"
                "    void PostTick()\n"
                "    {\n"
                "        step();\n"
                "    }\n"
                "    virtual void PureVirtual(int x) = 0;\n"
                "};\n",
                encoding="utf-8",
            )
            # Destructor lookup
            buf_dtor = io.StringIO()
            with redirect_stdout(buf_dtor):
                self.assertEqual(read_symbol.main([str(cpp_file), "~GameActor"]), 0)
            self.assertIn("cleanup();", buf_dtor.getvalue())

            # Outer class preserved on type_stack after InnerCache & Mode closed
            buf_post = io.StringIO()
            with redirect_stdout(buf_post):
                self.assertEqual(read_symbol.main([str(cpp_file), "GameActor.PostTick"]), 0)
            self.assertIn("step();", buf_post.getvalue())

            # Real prototype fallback works
            buf_proto = io.StringIO()
            with redirect_stdout(buf_proto):
                self.assertEqual(read_symbol.main([str(cpp_file), "PureVirtual"]), 0)
            self.assertIn("PureVirtual(int x) = 0;", buf_proto.getvalue())

            # Bare function call cleanup() inside body must NOT be returned as a false-positive symbol
            err_call = io.StringIO()
            with redirect_stderr(err_call):
                self.assertEqual(read_symbol.main([str(cpp_file), "cleanup"]), 1)

    def test_ts_arrow_functions_destructured_params_and_call_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ts_file = Path(tmp) / "Button.tsx"
            ts_file.write_text(
                "export const Button = ({ label = 'OK' }: Props): { ok: boolean } => {\n"
                "  await trackClick({ id: 1 });\n"
                "  render(label);\n"
                "  return { ok: Boolean(label) };\n"
                "};\n\n"
                "export function checkStatus(id: string): { ok: boolean } {\n"
                "  return { ok: id.length > 0 };\n"
                "}\n\n"
                "export async function loadPayload(id: string): Promise<{ ok: boolean }> {\n"
                "  return { ok: Boolean(id) };\n"
                "}\n\n"
                "export function maybeStatus(id: string): { ok: boolean } | null {\n"
                "  return id ? { ok: true } : null;\n"
                "}\n\n"
                "export const double = (n: number) => n * 2;\n",
                encoding="utf-8",
            )
            syms = repo_map.extract_symbols(ts_file)
            self.assertIn("fn Button:1", syms)
            self.assertIn("fn checkStatus:7", syms)
            self.assertIn("fn loadPayload:11", syms)
            self.assertIn("fn maybeStatus:15", syms)
            self.assertIn("fn double:19", syms)

            buf_btn = io.StringIO()
            with redirect_stdout(buf_btn):
                self.assertEqual(read_symbol.main([str(ts_file), "Button"]), 0)
            self.assertIn("return { ok: Boolean(label) };", buf_btn.getvalue())
            self.assertNotIn("checkStatus", buf_btn.getvalue())

            buf_chk = io.StringIO()
            with redirect_stdout(buf_chk):
                self.assertEqual(read_symbol.main([str(ts_file), "checkStatus"]), 0)
            self.assertIn("id.length > 0", buf_chk.getvalue())

            buf_async = io.StringIO()
            with redirect_stdout(buf_async):
                self.assertEqual(read_symbol.main([str(ts_file), "loadPayload"]), 0)
            self.assertIn("Boolean(id)", buf_async.getvalue())

            buf_union = io.StringIO()
            with redirect_stdout(buf_union):
                self.assertEqual(read_symbol.main([str(ts_file), "maybeStatus"]), 0)
            self.assertIn("return id ? { ok: true } : null;", buf_union.getvalue())

            buf_dbl = io.StringIO()
            with redirect_stdout(buf_dbl):
                self.assertEqual(read_symbol.main([str(ts_file), "double"]), 0)
            self.assertIn("n * 2", buf_dbl.getvalue())

            # Calls with object literals `trackClick({ id: 1 });`, `await ...`, or `render(label);` must be rejected
            for call_name in ("trackClick", "render"):
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(read_symbol.main([str(ts_file), call_name]), 1)

            # C++ default brace initializer in parameter list `Vec3 pos = {0, 0, 0}`
            cpp_file = Path(tmp) / "spawn.cpp"
            cpp_file.write_text(
                "void spawn(Vec3 pos = {0, 0, 0}) {\n"
                "    initEntity(pos);\n"
                "}\n",
                encoding="utf-8",
            )
            buf_cpp = io.StringIO()
            with redirect_stdout(buf_cpp):
                self.assertEqual(read_symbol.main([str(cpp_file), "spawn"]), 0)
            self.assertIn("initEntity(pos);", buf_cpp.getvalue())

    def test_gdscript_and_missing_symbol_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gd_file = Path(tmp) / "player.gd"
            gd_file.write_text(
                "extends CharacterBody2D\n\n"
                "@rpc('any_peer')\n"
                "func sync_pos(pos: Vector2) -> void:\n"
                "    global_position = pos\n\n"
                "func jump() -> void:\n"
                "    velocity.y = -400\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = read_symbol.main([str(gd_file), "sync_pos"])
            self.assertEqual(rc, 0)
            self.assertIn("@rpc('any_peer')", buf.getvalue())
            self.assertNotIn("velocity.y", buf.getvalue())

            err = io.StringIO()
            with redirect_stderr(err):
                rc_missing = read_symbol.main([str(gd_file), "nonexistent"])
            self.assertEqual(rc_missing, 1)
            self.assertIn("Available:", err.getvalue())


class TestCgDoctor(unittest.TestCase):
    def test_init_git_repo_idempotent_and_leaves_gitignore_untouched(self) -> None:
        with safe_tempdir() as root:
            subprocess.run(["git", "init"], cwd=str(root), capture_output=True, check=True)
            gitignore = root / ".gitignore"
            original_gitignore = "*.log\nbuild/\n"
            gitignore.write_text(original_gitignore, encoding="utf-8")

            # First --init run creates .ai/ and adds .ai/ to .git/info/exclude
            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                rc1 = cg_doctor.main(["--path", str(root), "--init", "--json"])
            self.assertEqual(rc1, 0)
            res1 = json.loads(buf1.getvalue())
            self.assertTrue((root / ".ai").is_dir())
            self.assertTrue(res1["ai_dir_created"])
            self.assertTrue(res1["in_git_repo"])
            self.assertTrue(res1["exclude_updated"])
            self.assertFalse(res1["exclude_already_present"])

            exclude_path = Path(res1["exclude_file"])
            self.assertTrue(exclude_path.is_file())
            exclude_lines_1 = [
                ln.strip()
                for ln in exclude_path.read_text(encoding="utf-8").splitlines()
                if ln.strip() == ".ai/"
            ]
            self.assertEqual(len(exclude_lines_1), 1)
            self.assertEqual(gitignore.read_text(encoding="utf-8"), original_gitignore)
            self.assertEqual(cg_doctor.check_ai_git_ignored(root), (True, True))

            # Second --init run is idempotent (still exactly one .ai/ entry)
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cg_doctor.main(["--path", str(root), "--init", "--json"])
            self.assertEqual(rc2, 0)
            res2 = json.loads(buf2.getvalue())
            self.assertFalse(res2["ai_dir_created"])
            self.assertFalse(res2["exclude_updated"])
            self.assertTrue(res2["exclude_already_present"])

            exclude_lines_2 = [
                ln.strip()
                for ln in exclude_path.read_text(encoding="utf-8").splitlines()
                if ln.strip() == ".ai/"
            ]
            self.assertEqual(len(exclude_lines_2), 1)
            self.assertEqual(gitignore.read_text(encoding="utf-8"), original_gitignore)

    def test_init_non_git_directory_and_invalid_path(self) -> None:
        with safe_tempdir() as root:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cg_doctor.main(["--path", str(root), "--init"])
            self.assertEqual(rc, 0)
            self.assertTrue((root / ".ai").is_dir())
            self.assertIn("not a git repository", buf.getvalue())

            # Non-existent path returns exit code 1
            missing = root / "does_not_exist"
            err = io.StringIO()
            with redirect_stderr(err):
                rc_missing = cg_doctor.main(["--path", str(missing)])
            self.assertEqual(rc_missing, 1)
            self.assertIn("directory not found", err.getvalue())

    def test_stale_memory_detection_and_no_false_positives(self) -> None:
        with safe_tempdir() as root:
            subprocess.run(["git", "init"], cwd=str(root), capture_output=True, check=True)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cg_doctor.main(["--path", str(root), "--init"]), 0)

            src = root / "src"
            src.mkdir()
            (src / "engine.py").write_text(
                "MAX_RETRIES = 3\n\n"
                "def helper(x: int) -> int:\n"
                "    return x + 1\n\n"
                "class Engine:\n"
                "    def run(self) -> None:\n"
                "        pass\n",
                encoding="utf-8",
            )
            (src / "actor.cpp").write_text(
                "#define ACTOR_TAG 7\n"
                "class GameActor {\n"
                "public:\n"
                "    virtual ~GameActor() {}\n"
                "    void Tick(float dt) {\n"
                "        (void)dt;\n"
                "    }\n"
                "};\n",
                encoding="utf-8",
            )

            # Valid references + bare subdir filenames + short prose acronyms + non-path constructs
            (root / ".ai" / "STATE.md").write_text(
                "# State\n"
                "- `src/engine.py` (L1-L8) — `Engine.run()`, `helper`, `MAX_RETRIES` (`CLI`, `API`, `AST`, `URL`)\n"
                "- Bare filename in subdir: `engine.py` uses `Engine.run()` via `JSON` `SDK`\n"
                "- `src/actor.cpp` — `GameActor::Tick`, `~GameActor`, `ACTOR_TAG`\n"
                "- Docs: `https://example.com/missing/file.py` and `http://localhost:8080/app.ts`\n"
                "- Placeholder: `<skill_dir>/scripts/nonexistent.py` and `<path>/file.cpp`\n"
                "- Internal: `.ai/STATE.md`, `.ai/HANDOFF.md`, `.ai/last_run.log`\n"
                "- Command: `python scripts/missing_cmd.py --flag`\n"
                "<!-- Commented out: `src/ghost_comment.py` `GhostSym` -->\n"
                "```markdown\n"
                "- `src/in_code_fence.py` — `FakeFencedSymbol`\n"
                "```\n",
                encoding="utf-8",
            )
            (root / ".ai" / "HANDOFF.md").write_text(
                "# Handoff\n"
                "- Verified `src/engine.py` `Engine` and `src/actor.cpp` `GameActor::Tick`\n",
                encoding="utf-8",
            )

            buf_clean = io.StringIO()
            with redirect_stdout(buf_clean):
                rc_clean = cg_doctor.main(["--path", str(root), "--strict", "--json"])
            self.assertEqual(rc_clean, 0)
            clean_report = json.loads(buf_clean.getvalue())
            self.assertTrue(clean_report["healthy"])
            self.assertEqual(clean_report["stale_files"], [])
            self.assertEqual(clean_report["stale_symbols"], [])
            self.assertEqual(clean_report["warnings"], [])
            self.assertGreaterEqual(clean_report["memory_files"]["STATE.md"]["files_checked"], 2)
            self.assertGreaterEqual(clean_report["memory_files"]["STATE.md"]["symbols_checked"], 6)

            # Now introduce a missing file and a missing symbol across STATE.md and HANDOFF.md
            (root / ".ai" / "STATE.md").write_text(
                "# State\n"
                "- `src/renamed_engine.py` — old file\n"
                "- `src/engine.py` — `deleted_func`\n",
                encoding="utf-8",
            )
            (root / ".ai" / "HANDOFF.md").write_text(
                "# Handoff\n"
                "- `src/missing_handoff.cpp` — missing in handoff\n"
                "- `src/actor.cpp` — `GameActor::RemovedMethod`\n",
                encoding="utf-8",
            )

            # Default run (without --strict) exits 0 and reports stale items
            buf_default = io.StringIO()
            with redirect_stdout(buf_default):
                rc_default = cg_doctor.main(["--path", str(root)])
            self.assertEqual(rc_default, 0)
            text_out = buf_default.getvalue()
            self.assertIn("[STALE FILE]", text_out)
            self.assertIn("[STALE SYMBOL]", text_out)
            self.assertIn("src/renamed_engine.py", text_out)
            self.assertIn("deleted_func", text_out)
            self.assertIn("src/missing_handoff.cpp", text_out)
            self.assertIn("GameActor::RemovedMethod", text_out)

            # --strict run exits 1 and populates stale_files & stale_symbols in JSON
            buf_strict = io.StringIO()
            with redirect_stdout(buf_strict):
                rc_strict = cg_doctor.main(["--path", str(root), "--strict", "--json"])
            self.assertEqual(rc_strict, 1)
            stale_report = json.loads(buf_strict.getvalue())
            self.assertFalse(stale_report["healthy"])
            self.assertEqual(
                {sf["path"] for sf in stale_report["stale_files"]},
                {"src/renamed_engine.py", "src/missing_handoff.cpp"},
            )
            self.assertEqual(
                {ss["symbol"] for ss in stale_report["stale_symbols"]},
                {"deleted_func", "GameActor::RemovedMethod"},
            )

    def test_state_line_limit_json_output_and_token_savings(self) -> None:
        with safe_tempdir() as root:
            ai_dir = root / ".ai"
            ai_dir.mkdir()

            # Substantial source files so recon map saves significant tokens
            src = root / "src"
            src.mkdir()
            (src / "service.py").write_text(
                "def process_batch(items):\n"
                + "".join(f"    val_{i} = items[{i % 5}] * {i}  # padding line\n" for i in range(80))
                + "    return val_79\n",
                encoding="utf-8",
            )
            (src / "worker.py").write_text(
                "class Worker:\n"
                "    def execute(self):\n"
                + "".join(f"        step_{i} = {i} * 2  # worker body\n" for i in range(60))
                + "        return step_59\n",
                encoding="utf-8",
            )

            # STATE.md with exactly 80 lines triggers STATE_LINE_WARN_THRESHOLD warning
            state_lines = ["# State"] + [f"- Note line {i}" for i in range(1, 80)]
            self.assertEqual(len(state_lines), cg_doctor.STATE_LINE_WARN_THRESHOLD)
            (ai_dir / "STATE.md").write_text("\n".join(state_lines) + "\n", encoding="utf-8")

            # Verbose last_run.log with repetitive noise + 1 error so trim_log saves tokens
            log_lines = (
                [f"info: compiling module_{i}.cpp with verbose flags -O2 -Wall -Wextra" for i in range(120)]
                + ["warning: deprecated header included"] * 40
                + ["ERROR: undefined reference to Worker::execute()"]
                + [f"info: linking object_{i}.o" for i in range(80)]
            )
            (ai_dir / "last_run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

            buf_json = io.StringIO()
            with redirect_stdout(buf_json):
                rc_default = cg_doctor.main(["--path", str(root), "--json"])
            self.assertEqual(rc_default, 0)

            report = json.loads(buf_json.getvalue())
            self.assertFalse(report["healthy"])
            self.assertTrue(report["memory_files"]["STATE.md"]["over_limit"])
            self.assertEqual(report["memory_files"]["STATE.md"]["line_count"], 80)
            self.assertTrue(any("80 lines" in w for w in report["warnings"]))

            # Strict mode must fail because of the STATE.md >= 80 lines warning
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cg_doctor.main(["--path", str(root), "--strict"]), 1)

            # Recon token savings estimate
            recon = report["token_savings"]["recon"]
            self.assertEqual(recon["source_files"], 2)
            self.assertGreater(recon["source_bytes"], recon["map_bytes"])
            self.assertGreater(recon["saved_tokens_est"], 0)
            self.assertGreater(recon["reduction_pct"], 0.0)

            # last_run.log token savings estimate
            log_s = report["token_savings"]["last_run_log"]
            self.assertIsNotNone(log_s)
            self.assertEqual(log_s["raw_lines"], len(log_lines))
            self.assertLess(log_s["trimmed_lines"], log_s["raw_lines"])
            self.assertGreater(log_s["saved_tokens_est"], 0)
            self.assertGreater(log_s["reduction_pct"], 0.0)


class TestCgGuardHook(unittest.TestCase):
    def _run_hook_subprocess(
        self, stdin_text: str, extra_args: Optional[List[str]] = None
    ) -> subprocess.CompletedProcess:
        cmd = [sys.executable, "-B", str(SCRIPTS_DIR / "cg_guard_hook.py")]
        if extra_args:
            cmd.extend(extra_args)
        return subprocess.run(
            cmd,
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def test_antigravity_allow_deny_categories_and_workspace_scoped_segments(self) -> None:
        cwd = "C:/Users/dev/AppData/Local/Temp/my_project"

        # Normal source file under a Temp ancestor outside cwd MUST be allowed
        allow_payload = {
            "hookEventName": "PreToolUse",
            "cwd": cwd,
            "toolCall": {
                "name": "read_file",
                "args": {"Path": f"{cwd}/src/app.py"},
            },
        }
        proc_allow = self._run_hook_subprocess(json.dumps(allow_payload))
        self.assertEqual(proc_allow.returncode, 0)
        self.assertEqual(json.loads(proc_allow.stdout), {"decision": "allow"})

        # macOS ~/Library ancestor outside cwd must also NOT falsely block workspace source files
        mac_cwd = "/Users/dev/Library/Application Support/workspace"
        mac_resp, _ = cg_guard_hook.evaluate_payload(
            {
                "hookEventName": "PreToolUse",
                "cwd": mac_cwd,
                "toolCall": {
                    "name": "view_file",
                    "args": {"AbsolutePath": f"{mac_cwd}/src/index.ts"},
                },
            }
        )
        self.assertEqual(mac_resp, {"decision": "allow"})

        # Non-read tools are allowed even on blocked paths
        non_read_resp, _ = cg_guard_hook.evaluate_payload(
            {
                "hookEventName": "PreToolUse",
                "cwd": cwd,
                "toolCall": {
                    "name": "run_command",
                    "args": {"Path": f"{cwd}/package-lock.json"},
                },
            }
        )
        self.assertEqual(non_read_resp, {"decision": "allow"})

        # Blocked categories via Antigravity PreToolUse (exit 0 + decision=deny + reason)
        blocked_cases = [
            ("Path", f"{cwd}/package-lock.json", "lockfile"),
            ("path", f"{cwd}/uv.lock", "lockfile"),
            ("AbsolutePath", f"{cwd}/node_modules/pkg/index.js", "heavy directory"),
            ("file_path", f"{cwd}/Intermediate/Build/foo.cpp", "heavy directory"),
            ("TargetFile", f"{cwd}/Temp/generated.txt", "heavy directory"),
            ("file", f"{cwd}/static/bundle.min.js", "minified file"),
            ("Path", f"{cwd}/Content/Hero.uasset", "binary/asset"),
            ("Path", f"{cwd}/archives/release.zip", "binary/asset"),
        ]
        for arg_key, target, expected_category in blocked_cases:
            payload = {
                "hookEventName": "PreToolUse",
                "cwd": cwd,
                "toolCall": {
                    "name": "read_file",
                    "args": {arg_key: target},
                },
            }
            resp, warn = cg_guard_hook.evaluate_payload(payload)
            self.assertIsNone(warn)
            self.assertEqual(resp["decision"], "deny", f"Expected deny for {target}")
            self.assertIn("[context-guardian] Blocked reading", resp["reason"])
            self.assertIn(expected_category, resp["reason"])

        # Multimodal images & PDFs are ALLOWED by default, and blocked only with --block-media
        for media_path in (
            f"{cwd}/assets/screenshot.png",
            f"{cwd}/mockups/ui.jpg",
            f"{cwd}/mockups/hero.jpeg",
            f"{cwd}/docs/spec.pdf",
        ):
            media_payload = {
                "hookEventName": "PreToolUse",
                "cwd": cwd,
                "toolCall": {"name": "read_file", "args": {"Path": media_path}},
            }
            resp_default, _ = cg_guard_hook.evaluate_payload(media_payload)
            self.assertEqual(resp_default, {"decision": "allow"}, f"Expected allow by default for {media_path}")
            resp_strict, _ = cg_guard_hook.evaluate_payload(media_payload, block_media=True)
            self.assertEqual(resp_strict["decision"], "deny", f"Expected deny with --block-media for {media_path}")

        # Subprocess --block-media flag check
        media_proc = self._run_hook_subprocess(
            json.dumps(
                {
                    "hookEventName": "PreToolUse",
                    "cwd": cwd,
                    "toolCall": {"name": "read_file", "args": {"Path": f"{cwd}/assets/logo.png"}},
                }
            ),
            ["--block-media"],
        )
        self.assertEqual(media_proc.returncode, 0)
        self.assertEqual(json.loads(media_proc.stdout)["decision"], "deny")

        # Subprocess end-to-end deny check
        deny_proc = self._run_hook_subprocess(
            json.dumps(
                {
                    "hookEventName": "PreToolUse",
                    "cwd": cwd,
                    "toolCall": {
                        "name": "view_file",
                        "args": {"Path": f"{cwd}/package-lock.json"},
                    },
                }
            )
        )
        self.assertEqual(deny_proc.returncode, 0)
        deny_out = json.loads(deny_proc.stdout)
        self.assertEqual(deny_out["decision"], "deny")
        self.assertIn("package-lock.json", deny_out["reason"])

    def test_claude_code_allow_and_deny(self) -> None:
        cwd = "/workspace/project"

        # Allowed source file returns {}
        allow_proc = self._run_hook_subprocess(
            json.dumps(
                {
                    "tool_name": "Read",
                    "cwd": cwd,
                    "tool_input": {"file_path": f"{cwd}/src/main.rs"},
                }
            )
        )
        self.assertEqual(allow_proc.returncode, 0)
        self.assertEqual(json.loads(allow_proc.stdout), {})

        # Denied target returns hookSpecificOutput.permissionDecision == "deny"
        deny_proc = self._run_hook_subprocess(
            json.dumps(
                {
                    "tool_name": "Read",
                    "cwd": cwd,
                    "tool_input": {"file_path": f"{cwd}/Content/Level.uasset"},
                }
            )
        )
        self.assertEqual(deny_proc.returncode, 0)
        out = json.loads(deny_proc.stdout)
        hook_out = out["hookSpecificOutput"]
        self.assertEqual(hook_out["hookEventName"], "PreToolUse")
        self.assertEqual(hook_out["permissionDecision"], "deny")
        self.assertIn("[context-guardian] Blocked reading", hook_out["permissionDecisionReason"])
        self.assertIn("Level.uasset", hook_out["permissionDecisionReason"])

    def test_fail_open_on_empty_malformed_and_non_dict_stdin(self) -> None:
        for raw_stdin in ("", "   \n", "{not valid json", "[1, 2, 3]", "42"):
            proc = self._run_hook_subprocess(raw_stdin)
            self.assertEqual(proc.returncode, 0, f"Must exit 0 on stdin={raw_stdin!r}")
            self.assertEqual(json.loads(proc.stdout), {})
            self.assertEqual(proc.stderr.strip(), "")

    def test_session_warn_persists_state_and_skips_denied_reads(self) -> None:
        with safe_tempdir() as root:
            cwd = str(root)
            session_id = "conv-test-42"

            def _make_payload(target: str, sid: str = session_id) -> str:
                return json.dumps(
                    {
                        "hookEventName": "PreToolUse",
                        "conversationId": sid,
                        "cwd": cwd,
                        "toolCall": {
                            "name": "read_file",
                            "args": {"Path": target},
                        },
                    }
                )

            # Before `.ai/` exists, --session-warn must NOT implicitly create `.ai/` (keeps git status clean)
            p0 = self._run_hook_subprocess(_make_payload(f"{cwd}/src/a.py"), ["--session-warn", "1"])
            self.assertEqual(p0.returncode, 0)
            self.assertEqual(json.loads(p0.stdout), {"decision": "allow"})
            self.assertEqual(p0.stderr.strip(), "")
            self.assertFalse((root / ".ai").exists())

            # Once `.ai/` exists (e.g. after `cg init`), --session-warn tracks allowed reads
            (root / ".ai").mkdir()

            # 1st allowed read: count -> 1, no warning
            p1 = self._run_hook_subprocess(_make_payload(f"{cwd}/src/a.py"), ["--session-warn", "2"])
            self.assertEqual(p1.returncode, 0)
            self.assertEqual(json.loads(p1.stdout), {"decision": "allow"})
            self.assertEqual(p1.stderr.strip(), "")

            state_file = root / ".ai" / ".hook_state.json"
            self.assertTrue(state_file.is_file())
            self.assertEqual(json.loads(state_file.read_text(encoding="utf-8"))[session_id], 1)

            # Denied read: must NOT increment count and must NOT emit session warning
            p_deny = self._run_hook_subprocess(
                _make_payload(f"{cwd}/uv.lock"), ["--session-warn", "2"]
            )
            self.assertEqual(p_deny.returncode, 0)
            self.assertEqual(json.loads(p_deny.stdout)["decision"], "deny")
            self.assertEqual(p_deny.stderr.strip(), "")
            self.assertEqual(json.loads(state_file.read_text(encoding="utf-8"))[session_id], 1)

            # 2nd allowed read: count -> 2, emits stderr warning while still allowing
            p2 = self._run_hook_subprocess(_make_payload(f"{cwd}/src/b.py"), ["--session-warn", "2"])
            self.assertEqual(p2.returncode, 0)
            self.assertEqual(json.loads(p2.stdout), {"decision": "allow"})
            self.assertIn("2 reads", p2.stderr)
            self.assertIn("cg handoff", p2.stderr)
            self.assertEqual(json.loads(state_file.read_text(encoding="utf-8"))[session_id], 2)

            # 3rd allowed read: count -> 3, no warning
            p3 = self._run_hook_subprocess(_make_payload(f"{cwd}/src/c.py"), ["--session-warn", "2"])
            self.assertEqual(p3.returncode, 0)
            self.assertEqual(json.loads(p3.stdout), {"decision": "allow"})
            self.assertEqual(p3.stderr.strip(), "")
            self.assertEqual(json.loads(state_file.read_text(encoding="utf-8"))[session_id], 3)

            # 4th allowed read: count -> 4, emits stderr warning again
            p4 = self._run_hook_subprocess(_make_payload(f"{cwd}/src/d.py"), ["--session-warn", "2"])
            self.assertEqual(p4.returncode, 0)
            self.assertEqual(json.loads(p4.stdout), {"decision": "allow"})
            self.assertIn("4 reads", p4.stderr)
            self.assertEqual(json.loads(state_file.read_text(encoding="utf-8"))[session_id], 4)

            # True LRU eviction: refresh alphabetically-first key "aaa" so "bbb" (older) gets evicted
            seed_state = {"aaa": 1, "bbb": 1}
            for i in range(98):
                seed_state[f"s-{i:03d}"] = 1
            state_file.write_text(json.dumps(seed_state, indent=2) + "\n", encoding="utf-8")
            self.assertEqual(cg_guard_hook.record_session_read(cwd, "aaa"), 2)
            self.assertEqual(cg_guard_hook.record_session_read(cwd, "zzz-newest"), 1)
            loaded = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(len(loaded), cg_guard_hook._MAX_TRACKED_SESSIONS)
            self.assertIn("aaa", loaded)
            self.assertIn("zzz-newest", loaded)
            self.assertNotIn("bbb", loaded)
            self.assertEqual(list(loaded.keys())[-2:], ["aaa", "zzz-newest"])


class TestInstallersAndRuleTemplates(unittest.TestCase):
    def test_multi_editor_rule_templates_exist_and_reference_core_scripts(self) -> None:
        cursor_rule = REPO_ROOT / "extras" / "cursor-rule.mdc"
        windsurf_rule = REPO_ROOT / "extras" / "windsurf-rule.md"
        agents_snippet = REPO_ROOT / "extras" / "agents-snippet.md"

        self.assertTrue(cursor_rule.is_file(), "extras/cursor-rule.mdc missing")
        cursor_txt = cursor_rule.read_text(encoding="utf-8")
        self.assertTrue(cursor_txt.startswith("---\n"), "cursor-rule.mdc must have YAML frontmatter")
        self.assertIn("description:", cursor_txt)

        for path in (cursor_rule, windsurf_rule, agents_snippet):
            self.assertTrue(path.is_file(), f"{path.name} missing")
            content = path.read_text(encoding="utf-8")
            for script_name in ("repo_map.py", "read_symbol.py", "trim_log.py", "cg_doctor.py"):
                self.assertIn(script_name, content, f"{path.name} missing {script_name}")
            self.assertIn("<skill_dir>", content)

    def test_install_sh_flags_and_dry_run(self) -> None:
        install_sh = REPO_ROOT / "install.sh"
        sh_text = install_sh.read_text(encoding="utf-8")
        for flag in ("--codex", "--cursor", "--windsurf", "--project", "--project-dir", "--all-agents", "--dry-run"):
            self.assertIn(flag, sh_text)

        bash_bin = shutil.which("bash")
        if os.name == "nt" or not bash_bin:
            return

        # Syntax check
        chk = subprocess.run([bash_bin, "-n", str(install_sh)], capture_output=True, text=True, check=False)
        self.assertEqual(chk.returncode, 0, chk.stderr)

        with safe_tempdir() as fake_home:
            proj = fake_home / "myproj"
            proj.mkdir()
            env = {**os.environ, "HOME": str(fake_home)}

            # Default with neither ~/.claude nor ~/.gemini -> targets both
            p_def = subprocess.run(
                [bash_bin, str(install_sh), "--dry-run"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_def.returncode, 0, p_def.stderr)
            self.assertIn(".claude/skills/context-guardian", p_def.stdout)
            self.assertIn(".gemini/config/skills/context-guardian", p_def.stdout)
            self.assertFalse((fake_home / ".claude").exists())

            # --all-agents targets all 5 agent homes
            p_all = subprocess.run(
                [bash_bin, str(install_sh), "--all-agents", "--dry-run"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_all.returncode, 0, p_all.stderr)
            for marker in (".claude/", ".gemini/", ".codex/", ".cursor/", ".codeium/windsurf/"):
                self.assertIn(marker, p_all.stdout)

            # --project-dir + --cursor + --windsurf plans project skill + both rules + cg_doctor init (without touching global homes)
            p_proj = subprocess.run(
                [bash_bin, str(install_sh), "--project-dir", str(proj), "--cursor", "--windsurf", "--dry-run"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_proj.returncode, 0, p_proj.stderr)
            self.assertIn(".agents/skills/context-guardian", p_proj.stdout)
            self.assertIn(".cursor/rules/context-guardian.mdc", p_proj.stdout)
            self.assertIn(".windsurf/rules/context-guardian.md", p_proj.stdout)
            self.assertIn("cg_doctor.py", p_proj.stdout)
            self.assertNotIn(".cursor/skills/context-guardian", p_proj.stdout)
            self.assertNotIn(".codeium/windsurf/skills/context-guardian", p_proj.stdout)

            # Unknown flag exits 1
            p_bad = subprocess.run(
                [bash_bin, str(install_sh), "--unknown-flag"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(p_bad.returncode, 0)

    def test_install_ps1_flags_ast_and_dry_run(self) -> None:
        install_ps1 = REPO_ROOT / "install.ps1"
        ps1_text = install_ps1.read_text(encoding="utf-8")
        for flag in ("--codex", "--cursor", "--windsurf", "--project", "--project-dir", "--all-agents", "--dry-run"):
            self.assertIn(flag, ps1_text)

        ps_bin = shutil.which("powershell")
        if os.name != "nt" or not ps_bin:
            return

        # AST syntax check
        ast_cmd = (
            "$t=$null;$e=$null;"
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{install_ps1}',[ref]$t,[ref]$e);"
            "if($e.Count -gt 0){$e|ForEach-Object{Write-Error $_.ToString()};exit 1}"
        )
        chk = subprocess.run(
            [ps_bin, "-NoProfile", "-Command", ast_cmd],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)

        with safe_tempdir() as fake_home:
            proj = fake_home / "myproj"
            proj.mkdir()
            env = {**os.environ, "CG_HOME": str(fake_home)}

            # Default auto-detect when neither exists -> both Claude and Gemini
            p_def = subprocess.run(
                [ps_bin, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(install_ps1), "--dry-run"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_def.returncode, 0, p_def.stderr)
            self.assertIn(".claude\\skills\\context-guardian", p_def.stdout)
            self.assertIn(".gemini\\config\\skills\\context-guardian", p_def.stdout)
            self.assertFalse((fake_home / ".claude").exists())

            # --all-agents via POSIX flag
            p_all = subprocess.run(
                [ps_bin, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(install_ps1), "--all-agents", "--dry-run"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_all.returncode, 0, p_all.stderr)
            for marker in (".claude\\", ".gemini\\", ".codex\\", ".cursor\\", ".codeium\\windsurf\\"):
                self.assertIn(marker, p_all.stdout)

            # Native PowerShell switches: -ProjectDir + -Cursor + -Windsurf + -DryRun
            p_proj = subprocess.run(
                [
                    ps_bin,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(install_ps1),
                    "-ProjectDir",
                    str(proj),
                    "-Cursor",
                    "-Windsurf",
                    "-DryRun",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_proj.returncode, 0, p_proj.stderr)
            self.assertIn(".agents\\skills\\context-guardian", p_proj.stdout)
            self.assertIn(".cursor\\rules\\context-guardian.mdc", p_proj.stdout)
            self.assertIn(".windsurf\\rules\\context-guardian.md", p_proj.stdout)
            self.assertIn("cg_doctor.py", p_proj.stdout)
            self.assertNotIn(".cursor\\skills\\context-guardian", p_proj.stdout)
            self.assertNotIn(".codeium\\windsurf\\skills\\context-guardian", p_proj.stdout)

            # Relative -ProjectDir after Set-Location must resolve against PowerShell CWD, not .NET startup dir
            sub = (proj / "nested").resolve()
            sub.mkdir()
            rel_cmd = f"Set-Location '{proj}'; & '{install_ps1}' -ProjectDir nested -DryRun"
            p_rel = subprocess.run(
                [ps_bin, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", rel_cmd],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_rel.returncode, 0, p_rel.stderr)
            expected_nested = str(sub / ".agents" / "skills" / "context-guardian").lower()
            self.assertIn(expected_nested, p_rel.stdout.lower())

            # Unknown flag fails cleanly
            p_bad = subprocess.run(
                [ps_bin, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(install_ps1), "--unknown-flag"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(p_bad.returncode, 0)


class TestRepoInvariants(unittest.TestCase):
    def test_install_sh_and_python_scripts_use_lf_line_endings(self) -> None:
        script_files = list((REPO_ROOT / "scripts").glob("*.py"))
        script_names = {p.name for p in script_files}
        self.assertIn("cg_doctor.py", script_names)
        self.assertIn("cg_guard_hook.py", script_names)

        lf_files = [
            REPO_ROOT / "install.sh",
            REPO_ROOT / "tests" / "test_context_guardian.py",
            *script_files,
        ]
        for path in lf_files:
            self.assertNotIn(
                b"\r", path.read_bytes(), f"{path.name} must contain LF line endings only"
            )

    def test_hook_configs_and_guide_invariants(self) -> None:
        ag_path = REPO_ROOT / "extras" / "antigravity-hooks.json"
        self.assertTrue(ag_path.is_file(), "extras/antigravity-hooks.json missing")
        ag_cfg = json.loads(ag_path.read_text(encoding="utf-8"))
        self.assertIn("context-guardian-guard", ag_cfg)
        guard = ag_cfg["context-guardian-guard"]
        self.assertIs(guard["enabled"], True)
        self.assertIsInstance(guard["PreToolUse"], list)
        self.assertGreaterEqual(len(guard["PreToolUse"]), 1)
        ag_entry = guard["PreToolUse"][0]
        self.assertEqual(ag_entry["matcher"], "read_file|view_file")
        self.assertEqual(ag_entry["hooks"][0]["type"], "command")
        self.assertIn("cg_guard_hook.py", ag_entry["hooks"][0]["command"])

        claude_path = REPO_ROOT / "extras" / "claude-hooks.json"
        self.assertTrue(claude_path.is_file(), "extras/claude-hooks.json missing")
        claude_cfg = json.loads(claude_path.read_text(encoding="utf-8"))
        self.assertIn("hooks", claude_cfg)
        claude_pre = claude_cfg["hooks"]["PreToolUse"]
        self.assertIsInstance(claude_pre, list)
        self.assertGreaterEqual(len(claude_pre), 1)
        claude_entry = claude_pre[0]
        self.assertEqual(claude_entry["matcher"], "Read")
        self.assertEqual(claude_entry["hooks"][0]["type"], "command")
        self.assertIn("cg_guard_hook.py", claude_entry["hooks"][0]["command"])

        guide_path = REPO_ROOT / "references" / "hooks_guide.md"
        self.assertTrue(guide_path.is_file(), "references/hooks_guide.md missing")
        self.assertGreater(len(guide_path.read_text(encoding="utf-8").strip()), 0)

    def test_skill_md_stays_under_90_lines(self) -> None:
        skill_md = REPO_ROOT / "SKILL.md"
        line_count = len(skill_md.read_text(encoding="utf-8").splitlines())
        self.assertLess(line_count, 90, f"SKILL.md bloated to {line_count} lines (must be < 90)")

    def test_readme_assets_and_license_exist(self) -> None:
        self.assertTrue((REPO_ROOT / "LICENSE").is_file(), "LICENSE missing at repo root")
        self.assertTrue((REPO_ROOT / "assets" / "demo.png").is_file(), "assets/demo.png missing")


if __name__ == "__main__":
    unittest.main()
