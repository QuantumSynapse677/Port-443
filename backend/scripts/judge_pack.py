"""Insert the benchmark headline numbers into docs/JUDGE_PACK.md from a results file (never typed by hand).

    venv/Scripts/python.exe -m scripts.judge_pack [path/to/benchmark_results.json]

Default: data/benchmark_results.json, else docs/benchmark_results_n1000.json.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "docs" / "JUDGE_PACK.md"


def table(res: dict) -> str:
    m = res["metrics"]
    pct = lambda v: f"{v * 100:.1f}%"  # noqa: E731
    rows = [("Single-source leaks: right paper first", pct(m["single_top1"])), ("Right paper in the top 3", pct(m["single_top3"])),
            ("Mixed leaks: all sources found", pct(m["mixed_recall"])), ("Setter-memory leaks: right setter", pct(m["setter_accuracy"])),
            ("Fabricated leaks recognised", pct(m["fabricated_recall"])),
            ("**False accusations** (confident and wrong centre)", f"**{pct(m['false_accusation_rate'])}** ({m['false_accusations']} of {res['n']})"),
            ("Framing resistance (decoy paper never on top)", pct(m["framing_resistance"])),
            ("Trace time", f"{m['timing']['total']} s for {res['n']} leaks (mean {m['timing']['mean']} s)")]
    lines = ["| Metric | Result |", "|---|---|"] + [f"| {a} | {b} |" for a, b in rows]
    lines.append(f"\nn = {res['n']}, seed {res['seed']}, embeddings {res['embeddings']}, threshold {res['threshold']}, "
                 f"recorded {res['created_at']} at commit {res['git_commit']}.")
    return "\n".join(lines)


def main() -> int:
    candidates = [Path(sys.argv[1])] if len(sys.argv) > 1 else [ROOT / "backend" / "data" / "benchmark_results.json",
                                                                ROOT / "docs" / "benchmark_results_n1000.json"]
    src = next((p for p in candidates if p.exists()), None)
    if src is None:
        print("No benchmark results found; run the benchmark first.")
        return 1
    res = json.loads(src.read_text(encoding="utf-8"))
    text = PACK.read_text(encoding="utf-8")
    new = re.sub(r"<!-- BENCHMARK:START -->.*?<!-- BENCHMARK:END -->",
                 f"<!-- BENCHMARK:START -->\n{table(res)}\n<!-- BENCHMARK:END -->", text, flags=re.S)
    PACK.write_text(new, encoding="utf-8")
    print(f"Inserted benchmark numbers from {src} (n = {res['n']}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
