"""Extraction benchmark: same hand-labelled hi/bn/en cases (languages/*/cases.json) for every provider.

  backend/.venv/bin/python benchmark/run.py --provider rules
  backend/.venv/bin/python benchmark/run.py --provider ollama:qwen3:8b --provider ollama:gemma4:e4b --ollama http://localhost:11434

Scores the *validated* visit (what the app would show) and counts raw-model hallucinations separately.
"""
import argparse
import asyncio
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.engine.validate import validate_visit  # noqa: E402
from app.lang.packs import load_pack  # noqa: E402
from app.providers.base import ProviderError  # noqa: E402
from app.providers.extract_ollama import OllamaExtractor  # noqa: E402
from app.providers.extract_rules import RuleExtractor  # noqa: E402
from benchmark.score import score  # noqa: E402


def ollama_rss_mb() -> float | None:
    try:
        out = subprocess.run(["ps", "-axo", "rss,comm"], capture_output=True, text=True).stdout
        return sum(int(line.split()[0]) for line in out.splitlines()[1:] if "ollama" in line or "llama-server" in line) / 1024 or None
    except Exception:
        return None


async def run(provider_spec: str, url: str, langs: list[str]) -> dict:
    provider = RuleExtractor() if provider_spec == "rules" else OllamaExtractor(url, provider_spec.split(":", 1)[1])
    rows, latencies, peak = [], [], 0.0
    for lang in langs:
        pack = load_pack(lang)
        for case in pack.cases:
            t0 = time.perf_counter()
            try:
                raw = await provider.extract(case.transcript, pack, "bench")
                raw.transcript = [case.transcript]
                validated = validate_visit(raw, pack).model_dump(mode="json")
                raw_score = score(case.expected, raw.model_dump(mode="json"))
                s = score(case.expected, validated)
            except ProviderError:
                s = raw_score = score(case.expected, None)
            latencies.append(time.perf_counter() - t0)
            peak = max(peak, ollama_rss_mb() or 0.0)
            rows.append({"case": case.id, "kind": case.kind, **s, "raw_hallucinated": raw_score["hallucinated"], "seconds": round(latencies[-1], 2)})
            print(f"  {case.id:18} {s['fields_correct']}/{s['fields_expected']} correct, {s['wrong']} wrong, "
                  f"{s['hallucinated']} halluc. ({s['hallucinated_confirmed']} confirmed; raw {raw_score['hallucinated']}), {latencies[-1]:.1f}s", flush=True)
    total = lambda k: sum(r[k] for r in rows)  # noqa: E731
    return {
        "provider": provider_spec, "cases": rows,
        "summary": {"json_valid": f"{sum(r['json_valid'] for r in rows)}/{len(rows)}",
                    "accuracy": round(total("fields_correct") / max(1, total("fields_expected")), 3),
                    "wrong": total("wrong"), "hallucinated_after_validation": total("hallucinated"),
                    "hallucinated_confirmed": total("hallucinated_confirmed"),
                    "hallucinated_raw": total("raw_hallucinated"),
                    "latency_p50_s": round(statistics.median(latencies), 2),
                    "latency_p95_s": round(sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)], 2),
                    "ollama_peak_rss_mb": round(peak) if peak else None},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", action="append", required=True)
    ap.add_argument("--ollama", default="http://localhost:11434")
    ap.add_argument("--lang", action="append", default=None)
    args = ap.parse_args()
    out_dir = ROOT / "benchmark" / "results"
    out_dir.mkdir(exist_ok=True)
    for spec in args.provider:
        print(f"== {spec}")
        result = asyncio.run(run(spec, args.ollama, args.lang or ["hi", "bn", "en"]))
        (out_dir / f"{spec.replace(':', '_')}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
