"""Layer B: zero-instrumentation hardware branch tracing via perf.

The gold standard for machine-code branch coverage needs no recompile:
the CPU records every taken/not-taken conditional branch and perf decodes
the stream. Detection matrix, most precise first:

  1. Intel PT (`perf record -e intel_pt//u`) — TNT packets enumerate
     every conditional branch. Exhaustive.
  2. LBR branch-stack sampling (`perf record -b`) — taken-branch chains
     per sample. Very high fidelity on Intel.
  3. AMD IBS op sampling (`perf record -e ibs_op//`) — precise-instruction
     sampling; *statistical* branch coverage, not exhaustive.

Output follows the Zig fuzzer's content-addressed coverage-file idea:
a `seen-branches` JSON keyed by an FNV-1a hash of the sorted site list,
so runs from different builds never cross-merge, with per-site hit
counts resolved to source lines via perf's DWARF srcline.

Requires perf_event access (kernel.perf_event_paranoid <= 2 or
CAP_PERFMON). When nothing is available the layer reports `unavailable`
and does not fail the suite — layer A carries the ground truth.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from .util import DEFAULT_OUT, dump_json, content_key, log, run

EVENT_CANDIDATES = [
    ("intel-pt", ["-e", "intel_pt//u"], "exhaustive"),
    ("lbr", ["-b"], "taken-branch sampling"),
    ("ibs-op", ["-e", "ibs_op//"], "statistical"),
]


def _probe(event_args: list[str]) -> bool:
    with tempfile.TemporaryDirectory(prefix="mcbc-hw-") as tmp:
        data = Path(tmp) / "probe.data"
        proc = run(["perf", "record", *event_args, "-o", str(data), "--", "/bin/true"],
                   timeout=60)
        return proc.returncode == 0 and data.exists()


def detect() -> tuple[str, list[str], str] | None:
    if run(["perf", "--version"], timeout=30).returncode != 0:
        return None
    for name, event_args, fidelity in EVENT_CANDIDATES:
        if _probe(event_args):
            return name, event_args, fidelity
    return None


def _decode(data: Path, mode: str) -> list[str]:
    """Decode the perf data file into `file:line` branch-site strings."""
    if mode == "intel-pt":
        proc = run(["perf", "script", "--itrace=ib", "-i", str(data),
                    "--fields", "ip,srcline,sym"], timeout=1200)
    else:
        proc = run(["perf", "script", "-i", str(data),
                    "--fields", "ip,srcline,sym"], timeout=1200)
    if proc.returncode != 0:
        raise RuntimeError(f"perf script decode failed:\n{proc.stderr[-2000:]}")
    sites: list[str] = []
    for line in proc.stdout.splitlines():
        for token in line.split():
            if token and token != "[unknown]" and ":" in token and not token[0].isdigit():
                # perf srcline renders as file.c:NN
                if token.rsplit(":", 1)[-1].isdigit() and "/" in token:
                    sites.append(token)
    return sites


def run_hwtrace(command: list[str], out_dir: Path, *, cwd: Path | None = None) -> dict | None:
    """Run `command` under the best available trace and aggregate sites."""
    detected = detect()
    if detected is None:
        log("hw", "no hardware trace backend available "
                  "(needs Intel PT, LBR, or AMD IBS + perf_event access)")
        return None
    mode, event_args, fidelity = detected
    log("hw", f"using {mode} ({fidelity})")
    with tempfile.TemporaryDirectory(prefix="mcbc-hw-") as tmp:
        data = Path(tmp) / "trace.data"
        proc = run(["perf", "record", *event_args, "-o", str(data), "--", *command],
                   cwd=cwd, timeout=7200)
        if proc.returncode not in (0, 130):
            log("hw", f"perf record failed (exit {proc.returncode}): {proc.stderr[-500:]}")
            return None
        sites = _decode(data, mode)

    counts: dict[str, int] = {}
    for site in sites:
        counts[site] = counts.get(site, 0) + 1
    key = content_key(list(counts))
    payload = {
        "format": "monadc-seen-branches-v1",
        "mode": mode,
        "fidelity": fidelity,
        "content_key": key,
        "n_sites": len(counts),
        "sites": counts,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"seen-branches-{key}.json"
    dump_json(path, payload)
    top = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:10]
    for site, n in top:
        log("hw", f"hot: {n:9d}  {site}")
    log("hw", f"{len(counts)} distinct branch sites -> {path}")
    return payload
