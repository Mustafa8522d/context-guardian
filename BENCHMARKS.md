# How often does focus find the intended definition?

With a budget of 1,500 estimated tokens, the expected definition ranked first in **11 of 14 tasks**. That includes all five synthetic examples and six of nine tasks on this project's Python code. Three searches missed the expected definition. This small suite guided development, so treat it as a regression check. It cannot predict accuracy on a new repository or savings on a model bill.

## Reproduce the run

From a checkout of `main` with Python 3.10+ and Git:

```bash
python benchmarks/run.py --budget 1500 --runs 3
python benchmarks/run.py --budget 3000 --runs 3 --json
```

[The runner](benchmarks/run.py) defines each query and one expected (path, qualified name) pair. JSON includes the expected target, all returned pairs, rank, sizes and elapsed time. It creates temporary files for the five language examples and reads the checkout's `scripts/` for the other nine. No models or external projects are downloaded.

## Recorded results

Windows 11, CPython 3.12.10. Each row reports the median of three calls to `focus.search`, including directory traversal, Git root detection, parsing, ranking and formatting. Interpreter startup and fixture creation are excluded. The limit was three definitions per query. Filesystem caches, Git, hardware and source changes affect timings.

| Project | Query | Rank | Source bytes | Target file bytes | Context bytes | Median ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Python | invoice discount | 1 | 1266 | 667 | 129 | 25.28 |
| React/TSX | checkout button | 1 | 1453 | 758 | 118 | 26.94 |
| Unreal-style C++ | player sprint speed | 1 | 1527 | 796 | 137 | 26.30 |
| Rust | decode packet header | 1 | 1499 | 780 | 304 | 25.82 |
| Godot | reset jump cooldown | 1 | 828 | 433 | 93 | 25.74 |
| scripts/ | Fix Rust compiler error handling | 1 | 122325 | 18027 | 3086 | 87.65 |
| scripts/ | filter duplicate warnings | 1 | 122325 | 18027 | 2627 | 87.99 |
| scripts/ | stale memory references | 1 | 122325 | 33135 | 5651 | 88.62 |
| scripts/ | Python decorator | 1 | 122325 | 19567 | 2979 | 90.39 |
| scripts/ | session read warning | 1 | 122325 | 12128 | 4598 | 91.34 |
| scripts/ | modified git files | 1 | 122325 | 27259 | 5510 | 86.82 |
| scripts/ | remove repeated diagnostics | miss | 122325 | 18027 | 3447 | 88.72 |
| scripts/ | find missing files across sessions | miss | 122325 | 33135 | 4989 | 90.26 |
| scripts/ | locate matching closing brace | miss | 122325 | 19567 | 5803 | 89.69 |

Each synthetic example has two files with 24 distractor definitions and one target past the map's eight-symbol preview. They test extraction and ranking on small snippets. No framework, compiler or engine is run.

**Rank** counts an exact pair within the returned list. A miss means the expected pair was absent, even if related code appeared. **Source bytes** cover all eligible source files in the test directory. **Target file bytes** measure the entire file containing the expected definition. **Context bytes** measure all returned UTF-8 source blocks with paths, line numbers and line breaks. For example, the Rust compiler task produced 3,086 bytes including the requested scanner, compared with 18,027 bytes for its file. A short result that misses the target is still a miss.

## Where the search falls short

- “Remove repeated diagnostics” selected a nested helper and other diagnostic handlers. Asking for `preprocess_lines` identifies the full implementation.
- “Find missing files across sessions” matched file and session helpers. The intended function was `inspect_memory_file`.
- “Locate matching closing brace” ranked `find_brace_symbols` first. Too little budget remained for `scan_brace_end`. At 3,000 estimated tokens it ranked second, bringing the top-three total to 12 of 14.

The budget uses four UTF-8 bytes per estimated token, rounded up. It covers the returned context only. A model's tokenizer, follow-up reads and the quality of a final code change are outside this measurement.
