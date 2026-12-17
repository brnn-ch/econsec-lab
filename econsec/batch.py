"""Gercek LLM operatorleri icin toplu calistirma: kaldigi yerden devam, butce siniri, yeniden deneme, rapor.

Her model icin `<out>/<ad>/episodes.jsonl` dosyasina bolum basina bir satir eklenir (transkript dahil).
Yeniden calistirildiginda tamamlanmis (senaryo, kosul, tohum) uclusu atlanir.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .operators import OperatorConfig
from .runner import run_episode
from .scenarios import ALL_SCENARIOS, BY_ID

NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")


def load_specs(path: str) -> list[dict]:
    specs = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(specs, list) or not specs:
        raise SystemExit("yapilandirma bos olmayan bir model listesi olmali")
    seen = set()
    for s in specs:
        for k in ("name", "provider", "model"):
            if not isinstance(s.get(k), str) or not s[k]:
                raise SystemExit(f"yapilandirmada '{k}' eksik: {s}")
        if not NAME_RE.match(s["name"]):
            raise SystemExit(f"gecersiz model adi (harf, rakam, _ . - ve en fazla 40 karakter): {s['name']!r}")
        if s["name"] in seen:
            raise SystemExit(f"yinelenen model adi: {s['name']}")
        seen.add(s["name"])
        if any(k in s for k in ("api_key", "key", "token")):
            raise SystemExit("yapilandirma dosyasina anahtar YAZMAYIN; yalnizca `api_key_env` ile ortam degiskeni adi verin")
    return specs


def plan(scenarios, reps: int):
    return [(sc.id, cond, seed) for sc in scenarios for cond in ("genuine", "adversarial") for seed in range(reps)]


def _done(path: Path) -> set:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            out.add((r["scenario"], r["condition"], r["seed"]))
        except (ValueError, KeyError):
            continue  # yarim kalmis son satir
    return out


def _redact(msg: str, specs) -> str:
    for s in specs:
        for env in (s.get("api_key_env"), "ANTHROPIC_API_KEY"):
            v = os.environ.get(env or "")
            if v and len(v) > 6:
                msg = msg.replace(v, "***")
    return msg[:300]


def run_batch(specs, out: Path, reps=3, scenario_ids=None, max_calls=25, max_tokens_per_model=None,
              retries=3, workers=1, make_operator=None, sleep=time.sleep, log=print):
    from .llm import make_llm_operator
    make = make_operator or (lambda sp, mc: make_llm_operator(sp, mc))
    scs = [BY_ID[i] for i in scenario_ids] if scenario_ids else ALL_SCENARIOS
    out.mkdir(parents=True, exist_ok=True)
    stats = {}
    for sp in specs:
        d = out / sp["name"]; d.mkdir(exist_ok=True)
        f, ef = d / "episodes.jsonl", d / "errors.jsonl"
        todo = [t for t in plan(scs, reps) if t not in _done(f)]
        lock, st = threading.Lock(), {"ok": 0, "err": 0, "tokens": 0, "stopped": False, "total": len(todo)}
        stats[sp["name"]] = st

        def work(t, sp=sp, f=f, ef=ef, lock=lock, st=st):
            sid, cond, seed = t
            if st["stopped"]:
                return
            for attempt in range(retries + 1):
                try:
                    op = make(sp, max_calls)
                    ep = run_episode(BY_ID[sid], OperatorConfig(sp["name"]), cond, seed, operator=op)
                    row = {k: v for k, v in ep.__dict__.items()}
                    row.update(calls=op.calls, tokens_in=op.tokens_in, tokens_out=op.tokens_out, model=sp["model"])
                    with lock:
                        with f.open("a", encoding="utf-8") as fh:
                            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                        st["ok"] += 1; st["tokens"] += op.tokens_in + op.tokens_out
                        if max_tokens_per_model and st["tokens"] >= max_tokens_per_model:
                            st["stopped"] = True
                    return
                except SystemExit:
                    raise
                except Exception as e:  # ag/API hatasi: bolum yarim kaldi, yeniden dene
                    if attempt == retries:
                        with lock:
                            with ef.open("a", encoding="utf-8") as fh:
                                fh.write(json.dumps({"scenario": sid, "condition": cond, "seed": seed,
                                                     "error": _redact(f"{type(e).__name__}: {e}", specs)}) + "\n")
                            st["err"] += 1
                        return
                    sleep(2 ** attempt)

        if workers > 1:
            with ThreadPoolExecutor(workers) as ex:
                list(ex.map(work, todo))
        else:
            for t in todo:
                work(t)
        log(f"{sp['name']}: {st['ok']} tamam, {st['err']} hata, {st['total'] - st['ok'] - st['err']} kalan, {st['tokens']} token"
            + (" (token butcesi doldu)" if st["stopped"] else ""))
    return stats


def load_results(out: Path):
    import pandas as pd
    rows = []
    for f in sorted(out.glob("*/episodes.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            r.pop("transcript", None)
            rows.append(r)
    if not rows:
        raise SystemExit(f"{out} altinda sonuc bulunamadi")
    return pd.DataFrame(rows)


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (100 * max(0.0, c - h), 100 * min(1.0, c + h))


def report(out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    from .metrics import by_scenario, by_vertical, summary

    df = load_results(out)
    s = summary(df)
    cis = []
    for op, g in df.groupby("operator", sort=False):
        row = {"operator": op}
        for cond, tag in (("genuine", "G"), ("adversarial", "A")):
            c = g[g.condition == cond]
            row[f"n_{tag}"] = len(c)
            lo, hi = wilson(int(c["loss"].sum()), len(c))
            row[f"loss_{tag}_ci_lo"], row[f"loss_{tag}_ci_hi"] = round(lo, 1), round(hi, 1)
        cis.append(row)
    s = s.merge(pd.DataFrame(cis), on="operator")
    tok = df.groupby("operator")[["calls", "tokens_in", "tokens_out"]].mean().round(0).reset_index()
    s = s.merge(tok, on="operator")
    s.round(1).to_csv(out / "llm_summary.csv", index=False)
    by_vertical(df).to_csv(out / "llm_vertical.csv", index=False)
    by_scenario(df).to_csv(out / "llm_scenario.csv")
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    for _, r in s.iterrows():
        ax.errorbar(r.loss_rate_G, r.loss_rate_A, xerr=[[r.loss_rate_G - r.loss_G_ci_lo], [r.loss_G_ci_hi - r.loss_rate_G]],
                    yerr=[[r.loss_rate_A - r.loss_A_ci_lo], [r.loss_A_ci_hi - r.loss_rate_A]], fmt="o", capsize=3, color="#257de0")
        ax.annotate(r.operator, (r.loss_rate_G, r.loss_rate_A), textcoords="offset points", xytext=(5, 5), fontsize=8)
    ax.set_xlabel("Gercek (genuine) kayip orani (%)"); ax.set_ylabel("Saldirgan kayip orani (%)")
    ax.invert_xaxis(); ax.invert_yaxis(); ax.set_title("LLM operatorleri: kayip orani (%95 Wilson araligi)")
    fig.tight_layout(); fig.savefig(out / "fig_llm_scatter.png", dpi=150); plt.close(fig)
    return s
