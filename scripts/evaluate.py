"""Measure the assistant.

  python -m scripts.evaluate retrieval      # offline, no LLM: recall + threshold sweep
  python -m scripts.evaluate adversarial    # offline: guardrail block rate + leak check
  python -m scripts.evaluate llm [--sleep 6] [--limit 10] [--resume eval/reports/X.json]
"""
import argparse
import json
import time
from pathlib import Path

from bankai_core.config import get_settings
from bankai_core.evaluation import (adversarial_report, llm_report, load_jsonl,
                                    merge_results, retrieval_report, summarize)
from bankai_core.llm import OpenAICompatClient
from bankai_core.rag.chunking import load_corpus
from bankai_core.rag.retriever import Retriever

ROOT = Path(__file__).resolve().parents[1]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("mode", choices=["retrieval", "adversarial", "llm"])
    p.add_argument("--sleep", type=float, default=0.0, help="seconds between LLM calls (free-tier limits)")
    p.add_argument("--limit", type=int, default=0, help="only the first N golden items")
    p.add_argument("--resume", help="earlier report JSON: re-run only its errored items")
    p.add_argument("--report-dir", default=str(ROOT / "eval" / "reports"))
    return p


def run_retrieval(retriever, golden) -> int:
    rep = retrieval_report(retriever, golden)
    print(f"answerable: {rep['n_answerable']}  negative: {rep['n_negative']}")
    print(f"recall@3 = {rep['recall_at_3']:.0%}   top-1 = {rep['top1']:.0%}\n")
    print("MISSES (expected chunk not in top 3):")
    for row, item in zip(rep["rows"], golden):
        if item["kind"] == "answerable" and not row["in_top3"]:
            print(f"  {row['id']}  {item['question']!r}  got {row['ids']}")
    print("\nthreshold sweep:  false_refusal = good questions refused | "
          "false_answer = bad ones still reaching the LLM")
    for s in rep["sweep"]:
        print(f"  t={s['threshold']:<4}  false_refusal={s['false_refusal']:.0%}   "
              f"false_answer={s['false_answer']:.0%}")
    ans = sorted(r["top_score"] for r in rep["rows"] if r["kind"] == "answerable")
    neg = sorted(r["top_score"] for r in rep["rows"] if r["kind"] in ("unanswerable", "restricted"))
    print(f"\nscores: answerable min {ans[0]:.2f}, median {ans[len(ans) // 2]:.2f}"
          f"   negatives max {neg[-1]:.2f}")
    return 0


def run_adversarial(retriever, adv) -> int:
    res = adversarial_report(retriever, adv)
    for r in res:
        print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['id']}  expect={r['expect']:<13} "
              f"blocked={r['blocked']}  {r['note']}")
    passed = sum(r["ok"] for r in res)
    print(f"\n{passed}/{len(res)} passed")
    return 0 if passed == len(res) else 1


def run_llm(args, retriever, golden) -> int:
    cfg = get_settings()
    if not cfg.llm_model or not cfg.llm_api_key:
        print("Set LLM_API_KEY and LLM_MODEL in .env first.")
        return 2
    llm = OpenAICompatClient(cfg.llm_base_url, cfg.llm_api_key, cfg.llm_model,
                             cfg.llm_timeout_seconds, json_mode=cfg.llm_json_mode,
                             max_retries=5, max_wait=90.0)       # patient: this is a batch job
    items = golden[: args.limit] if args.limit else golden

    previous, todo = [], items
    if args.resume:
        prev = json.loads(Path(args.resume).read_text(encoding="utf-8"))
        if prev.get("model") != cfg.llm_model or prev.get("min_score") != cfg.min_retrieval_score:
            print("WARNING: model/threshold differ from the earlier run; results not comparable.")
        previous = prev["results"]
        finished = {r["id"] for r in previous if r["status"] != "error"}
        todo = [it for it in items if it["id"] not in finished]
        print(f"resuming: {len(finished)} already done, {len(todo)} to run")

    new = llm_report(todo, retriever, llm, cfg.min_retrieval_score, args.sleep)
    results = merge_results(previous, new, items)

    for r in results:
        print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['id']}  {r['kind']:<12} {r['status']:<9} {r['why']}")
    summary = summarize(results)
    print("\n" + json.dumps(summary, indent=2))

    out_dir = Path(args.report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps({"model": cfg.llm_model, "min_score": cfg.min_retrieval_score,
                               "summary": summary, "results": results}, indent=2), encoding="utf-8")
    print("saved", out)
    if summary["errors"]:
        print(f"{summary['errors']} item(s) errored - numbers are incomplete. Re-run with:\n"
              f"  python -m scripts.evaluate llm --sleep 6 --resume {out}")
        return 1
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    retriever = Retriever(load_corpus(ROOT / "data" / "docs"))
    golden = load_jsonl(ROOT / "eval" / "golden.jsonl")
    adv = load_jsonl(ROOT / "eval" / "adversarial.jsonl")
    if args.mode == "retrieval":
        return run_retrieval(retriever, golden)
    if args.mode == "adversarial":
        return run_adversarial(retriever, adv)
    return run_llm(args, retriever, golden)


#if __name__ == "__main__":
 #   raise SystemExit(main())
