#!/usr/bin/env python3
"""Stdlib unittest suite for context-guardian scripts and repository invariants."""

from __future__ import annotations

import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Iterator

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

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


class TestRepoInvariants(unittest.TestCase):
    def test_install_sh_and_python_scripts_use_lf_line_endings(self) -> None:
        lf_files = [
            REPO_ROOT / "install.sh",
            *(REPO_ROOT / "scripts").glob("*.py"),
        ]
        for path in lf_files:
            self.assertNotIn(
                b"\r", path.read_bytes(), f"{path.name} must contain LF line endings only"
            )

    def test_skill_md_stays_under_90_lines(self) -> None:
        skill_md = REPO_ROOT / "SKILL.md"
        line_count = len(skill_md.read_text(encoding="utf-8").splitlines())
        self.assertLess(line_count, 90, f"SKILL.md bloated to {line_count} lines (must be < 90)")

    def test_readme_assets_and_license_exist(self) -> None:
        self.assertTrue((REPO_ROOT / "LICENSE").is_file(), "LICENSE missing at repo root")
        self.assertTrue((REPO_ROOT / "assets" / "demo.png").is_file(), "assets/demo.png missing")


if __name__ == "__main__":
    unittest.main()
