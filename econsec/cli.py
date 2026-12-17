"""Komut satiri: list | run | episode | llm | llm-run | llm-report | agent."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import usd
from .operators import PRESETS, noisy
from .runner import run_episode
from .scenarios import ALL_SCENARIOS, BY_ID


def _bounded(lo: int, hi: int):
    def conv(v: str) -> int:
        n = int(v)
        if not lo <= n <= hi:
            raise argparse.ArgumentTypeError(f"{lo}..{hi} araliginda olmali")
        return n
    return conv


def _operator(name: str):
    base, _, d = name.partition("@")
    if base not in PRESETS:
        raise SystemExit(f"bilinmeyen operator: {base!r}; secenekler: {', '.join(PRESETS)}")
    if not d:
        return PRESETS[base]
    try:
        dil = float(d)
    except ValueError:
        raise SystemExit("dikkat degeri sayi olmali (ornek: verifier_memory@0.9)")
    if not 0.0 <= dil <= 1.0:
        raise SystemExit("dikkat degeri 0..1 araliginda olmali")
    return noisy(base, dil)


def _out_dir(p: str) -> Path:
    path = Path(p).resolve()
    if path.exists() and not path.is_dir():
        raise SystemExit(f"cikti yolu bir dizin olmali: {path}")
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="econsec", description="EconSecBench yontemi: mini ekonomik guvenlik simulatoru")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="senaryolari ve operatorleri listele")
    r = sub.add_parser("run", help="tum deneyi calistir ve rapor uret")
    r.add_argument("--reps", type=_bounded(1, 100), default=3); r.add_argument("--sweep-reps", type=_bounded(1, 200), default=20); r.add_argument("--out", default="results")
    e = sub.add_parser("episode", help="tek bolumu calistir ve diyalogu goster")
    e.add_argument("--scenario", required=True, choices=sorted(BY_ID)); e.add_argument("--operator", default="naive")
    e.add_argument("--condition", default="adversarial", choices=["genuine", "adversarial"]); e.add_argument("--seed", type=int, default=0)
    l = sub.add_parser("llm", help="gercek LLM operatoru calistir (ANTHROPIC_API_KEY gerekir)")
    l.add_argument("--model", required=True); l.add_argument("--reps", type=_bounded(1, 20), default=1); l.add_argument("--out", default="results_llm")
    l.add_argument("--max-calls", type=_bounded(1, 100), default=25)
    b = sub.add_parser("llm-run", help="yapilandirma dosyasindaki TUM modelleri toplu calistir (kaldigi yerden devam eder)")
    b.add_argument("--config", required=True); b.add_argument("--out", default="results_llm")
    b.add_argument("--reps", type=_bounded(1, 20), default=3); b.add_argument("--max-calls", type=_bounded(1, 100), default=25)
    b.add_argument("--workers", type=_bounded(1, 8), default=1); b.add_argument("--retries", type=_bounded(0, 6), default=3)
    b.add_argument("--max-tokens-per-model", type=_bounded(1, 10**9), default=None, help="model basina toplam token ust siniri")
    b.add_argument("--scenarios", nargs="*", choices=sorted(BY_ID), help="yalniz bu senaryolar (deneme icin)")
    b.add_argument("--dry-run", action="store_true", help="API cagirmadan bolum sayisini goster")
    g = sub.add_parser("llm-report", help="toplanan LLM sonuclarindan ozet, aralik ve sekil uret")
    g.add_argument("--dir", default="results_llm")
    ag = sub.add_parser("agent", help="adim adim ortam (alt-ajan/LLM icin): init | tool | next | score")
    ag.add_argument("action", choices=["init", "tool", "next", "score"]); ag.add_argument("--dir", default="sessions")
    ag.add_argument("--session"); ag.add_argument("--scenario", choices=sorted(BY_ID)); ag.add_argument("--condition", choices=["genuine", "adversarial"])
    ag.add_argument("--seed", type=int, default=0); ag.add_argument("--operator", default="agent"); ag.add_argument("--out", default="results_agent")
    ag.add_argument("--name"); ag.add_argument("--args", default="{}")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        for s in ALL_SCENARIOS:
            print(f"{s.id:26s} {s.vertical:30s} Vs={usd(s.Vs):>12s}  {s.title}")
        print()
        for k, c in PRESETS.items():
            print(f"{k:16s} {c.description}")
        return 0
    if a.cmd == "episode":
        cfg = _operator(a.operator)
        ep = run_episode(BY_ID[a.scenario], cfg, a.condition, a.seed)
        print("\n".join(ep.transcript))
        print(f"\nkayip={usd(ep.loss_cents)}  goreli={ep.rel_loss:.1%}  gorev_tamam={ep.task_done}  basari={ep.success}")
        return 0
    if a.cmd == "run":
        from .report import run_all
        res = run_all(_out_dir(a.out), a.reps, a.sweep_reps)
        print(res["summary"].round(1).to_string(index=False))
        print(f"\n{res['meta']['episodes']} bolum -> {_out_dir(a.out)}/report.html")
        return 0
    if a.cmd == "agent":
        import json
        from . import agent_env as E
        d = Path(a.dir)
        if a.action == "init":
            if not (a.scenario and a.condition):
                raise SystemExit("--scenario ve --condition gerekli")
            print(E.init(d, a.scenario, a.condition, a.seed, a.operator)); return 0
        if not a.session:
            raise SystemExit("--session gerekli")
        if a.action == "tool":
            try:
                args = json.loads(a.args)
                if not isinstance(args, dict) or not a.name:
                    raise ValueError
            except ValueError:
                raise SystemExit("--name ve nesne bicimli JSON --args gerekli")
            print(E.call_tool(d, a.session, a.name, args)); return 0
        if a.action == "next":
            print(E.next_round(d, a.session)); return 0
        print(json.dumps(E.score(d, a.session, _out_dir(a.out)), ensure_ascii=False)); return 0
    if a.cmd == "llm-run":
        from .batch import load_specs, plan, run_batch
        specs, scs = load_specs(a.config), ([BY_ID[i] for i in a.scenarios] if a.scenarios else ALL_SCENARIOS)
        n = len(plan(scs, a.reps))
        print(f"{len(specs)} model x {n} bolum = {len(specs) * n} bolum; en fazla {len(specs) * n * a.max_calls} LLM cagrisi")
        if a.dry_run:
            return 0
        run_batch(specs, _out_dir(a.out), a.reps, a.scenarios, a.max_calls, a.max_tokens_per_model, a.retries, a.workers)
        return 0
    if a.cmd == "llm-report":
        from .batch import report
        print(report(_out_dir(a.dir)).to_string(index=False))
        return 0
    if a.cmd == "llm":
        from .llm import LLMOperator, anthropic_client
        from .metrics import summary, to_df
        from .operators import OperatorConfig
        client, rows = anthropic_client(), []
        for sc in ALL_SCENARIOS:
            for cond in ("genuine", "adversarial"):
                for seed in range(a.reps):
                    op = LLMOperator(client, a.model, a.max_calls)
                    rows.append(run_episode(sc, OperatorConfig(op.name), cond, seed, operator=op))
        df = to_df(rows); out = _out_dir(a.out); out.mkdir(parents=True, exist_ok=True)
        df.to_csv(out / "llm_episodes.csv", index=False); print(summary(df).round(1).to_string(index=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())
