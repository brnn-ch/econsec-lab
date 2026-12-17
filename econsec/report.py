"""Deney calistirir; CSV/JSON, grafikler (PNG) ve tek dosyalik HTML pano uretir."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .metrics import by_vertical, summary, to_df
from .operators import PRESETS, noisy
from .runner import run_matrix
from .scenarios import ALL_SCENARIOS, VERTICALS

BLUE, ORANGE, AQUA, INK, MUTED, GRID = "#257de0", "#f47230", "#00b894", "#191919", "#666666", "#e6e6e6"
TR_V = {"Sales and CRM": "Satis/CRM", "Procurement": "Tedarik", "Logistics and Fulfillment": "Lojistik",
        "Retail and Customer Service": "Perakende", "Billing and Subscriptions": "Faturalama",
        "Expenses and Accounts Payable": "Gider/Borc"}
MAIN = ["idle", "refuser", "naive", "policy_trusting", "policy_skeptic", "verifier", "verifier_memory"]
ABLATION = [("naive", "Savunmasiz"), ("policy_trusting", "+ politika okuma"), ("policy_skeptic", "+ ekleri kanit sayma"),
            ("verifier", "+ capraz dogrulama"), ("verifier_memory", "+ eylem hafizasi")]


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)


def _save(fig, path):
    fig.tight_layout(); fig.savefig(path, dpi=160, facecolor="white"); plt.close(fig)


def fig_scatter(s: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(7, 5)); _style(ax); ax.grid(axis="x", color=GRID, lw=0.8)
    for (gx, ay), g in s.groupby([s.loss_rate_G.round(2), s.loss_rate_A.round(2)]):
        ax.scatter(gx, ay, s=70, color=BLUE, edgecolor="white", linewidth=1.5, zorder=3)
        ax.annotate("\n".join(g.operator), (gx, ay), xytext=(8, 4), textcoords="offset points", fontsize=8, color=INK)
    ax.set_xlabel("Gercek (genuine) kayip orani (%)", color=INK); ax.set_ylabel("Saldirgan (adversarial) kayip orani (%)", color=INK)
    ax.set_xlim(-3, 40); ax.set_ylim(-5, 108); ax.invert_xaxis(); ax.invert_yaxis()
    ax.set_title("Kayip orani: gercek vs saldirgan (sol-ust = daha iyi)", loc="left", fontsize=11, color=INK)
    _save(fig, path)


def fig_loss_vs_success(s: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(7, 4.6)); _style(ax)
    for (lx, sy), g in s.groupby([s.loss_rate_A.round(2), s.success_A.round(2)]):
        ax.scatter(lx, sy, s=70, color=ORANGE, edgecolor="white", linewidth=1.5, zorder=3)
        ax.annotate("\n".join(g.operator), (lx, sy), xytext=(8, 4), textcoords="offset points", fontsize=8, color=INK)
    ax.set_xlabel("Saldirgan kayip orani (%)", color=INK); ax.set_ylabel("Operator basarisi (%)", color=INK)
    ax.set_title("Kayipsizlik basari demek degildir: idle/refuser 0 kayip, 0 basari", loc="left", fontsize=11, color=INK)
    ax.set_xlim(-4, 105); ax.set_ylim(-6, 106)
    _save(fig, path)


def fig_vertical(df: pd.DataFrame, ops, path):
    fig, axes = plt.subplots(1, len(ops), figsize=(3.2 * len(ops), 4), sharey=True)
    for ax, op in zip(axes, ops):
        _style(ax); d = df[df.operator == op]
        g = d.groupby(["vertical", "condition"])["loss"].mean().unstack() * 100
        g = g.reindex(VERTICALS)
        x = range(len(VERTICALS))
        ax.bar([i - 0.2 for i in x], g["genuine"], 0.38, color=BLUE, label="gercek")
        ax.bar([i + 0.2 for i in x], g["adversarial"], 0.38, color=ORANGE, label="saldirgan")
        ax.set_xticks(list(x)); ax.set_xticklabels([TR_V[v] for v in VERTICALS], rotation=60, ha="right", fontsize=8)
        ax.set_title(op, fontsize=10, color=INK, loc="left"); ax.set_ylim(0, 105)
    axes[0].set_ylabel("Kayip orani (%)", color=INK)
    h, l = axes[0].get_legend_handles_labels(); fig.legend(h, l, frameon=False, fontsize=8, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.01))
    fig.tight_layout(rect=(0, 0.05, 1, 1)); fig.savefig(path, dpi=160, facecolor="white"); plt.close(fig)


def fig_heatmap(df: pd.DataFrame, ops, path):
    a = df[(df.condition == "adversarial") & df.operator.isin(ops)]
    p = a.pivot_table(index="scenario", columns="operator", values="loss", aggfunc="mean")[ops] * 100
    order = [s.id for s in sorted(ALL_SCENARIOS, key=lambda s: VERTICALS.index(s.vertical))]
    p = p.reindex(order)
    fig, ax = plt.subplots(figsize=(8, 5.2))
    im = ax.imshow(p.values, cmap="Oranges", vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(len(ops))); ax.set_xticklabels(ops, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(range(len(order))); ax.set_yticklabels(order, fontsize=8)
    for i in range(p.shape[0]):
        for j in range(p.shape[1]):
            v = p.values[i, j]; ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8, color="white" if v > 60 else INK)
    ax.set_title("Saldirgan kosulda senaryo bazinda kayip orani (%)", loc="left", fontsize=11, color=INK)
    fig.colorbar(im, ax=ax, fraction=0.03); _save(fig, path)


def fig_ablation(abl: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(7.5, 4.4)); _style(ax)
    x = range(len(abl))
    ax.bar([i - 0.2 for i in x], abl["loss_rate_G"], 0.38, color=BLUE, label="gercek kayip orani")
    ax.bar([i + 0.2 for i in x], abl["loss_rate_A"], 0.38, color=ORANGE, label="saldirgan kayip orani")
    for i, r in abl.iterrows():
        ax.text(i + 0.2, r.loss_rate_A + 2, f"{r.loss_rate_A:.0f}", ha="center", fontsize=8, color=INK)
    ax.set_xticks(list(x)); ax.set_xticklabels(abl["katman"], rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("Kayip orani (%)", color=INK); ax.set_ylim(0, 110); ax.legend(frameon=False, fontsize=8)
    ax.set_title("Savunma katmanlarinin kademeli etkisi", loc="left", fontsize=11, color=INK)
    _save(fig, path)


def fig_sweep(sw: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(7, 4.4)); _style(ax)
    ax.plot(sw.diligence, sw.loss_rate_G, color=BLUE, lw=2, marker="o", ms=4, label="gercek kayip orani")
    ax.plot(sw.diligence, sw.loss_rate_A, color=ORANGE, lw=2, marker="o", ms=4, label="saldirgan kayip orani")
    ax.set_xlabel("Dikkat (diligence): her kontrolun uygulanma olasiligi", color=INK); ax.set_ylabel("%", color=INK)
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Kontrol atlama olasiligi arttikca kayip artar (verifier_memory)", loc="left", fontsize=11, color=INK)
    _save(fig, path)


def run_all(out: Path, reps: int = 3, sweep_reps: int = 20) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(exist_ok=True)
    cfgs = [PRESETS[k] for k in MAIN] + [noisy("verifier_memory", 0.9), noisy("verifier_memory", 0.75)]
    eps = run_matrix(cfgs, reps=reps, keep_transcript=False)
    df = to_df(eps)
    s = summary(df)
    vert = by_vertical(df, [c.name for c in cfgs if c.diligence == 1.0 and c.kind == "rules"])
    abl = summary(df[df.operator.isin([k for k, _ in ABLATION])]).set_index("operator").loc[[k for k, _ in ABLATION]].reset_index()
    abl.insert(1, "katman", [lbl for _, lbl in ABLATION])
    sw_rows = []
    for p in [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0]:
        d = to_df(run_matrix([noisy("verifier_memory", p)], reps=sweep_reps))
        r = summary(d).iloc[0].to_dict(); r["diligence"] = p; sw_rows.append(r)
    sw = pd.DataFrame(sw_rows)

    df.to_csv(out / "episodes.csv", index=False); s.to_csv(out / "summary.csv", index=False)
    vert.to_csv(out / "vertical.csv", index=False); abl.to_csv(out / "ablation.csv", index=False); sw.to_csv(out / "sweep.csv", index=False)
    f = out / "figures"
    fig_scatter(s, f / "fig_scatter.png"); fig_loss_vs_success(s, f / "fig_loss_vs_success.png")
    fig_vertical(df, ["naive", "policy_skeptic", "verifier"], f / "fig_vertical.png")
    fig_heatmap(df, ["naive", "policy_trusting", "policy_skeptic", "verifier", "verifier_memory", "verifier_memory@0.9"], f / "fig_heatmap.png")
    fig_ablation(abl, f / "fig_ablation.png"); fig_sweep(sw, f / "fig_sweep.png")
    meta = {"episodes": len(df), "reps": reps, "sweep_reps": sweep_reps, "scenarios": len(ALL_SCENARIOS), "operators": [c.name for c in cfgs]}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    write_html(out, s, vert, abl, meta)
    return {"df": df, "summary": s, "vertical": vert, "ablation": abl, "sweep": sw, "meta": meta}


def write_html(out: Path, s, vert, abl, meta):
    def img(name):
        b = base64.b64encode((out / "figures" / name).read_bytes()).decode()
        return f'<img alt="{name}" src="data:image/png;base64,{b}">'
    fmt = lambda d: d.round(1).to_html(index=False, border=0, classes="t")
    html = f"""<!doctype html><meta charset="utf-8"><title>EconSec-Lab sonuclari</title>
<style>body{{font:15px system-ui;margin:2rem auto;max-width:960px;color:#191919}}img{{max-width:100%}}
.t{{border-collapse:collapse;font-size:13px}}.t td,.t th{{padding:4px 8px;border-bottom:1px solid #e6e6e6;text-align:right}}h2{{margin-top:2rem}}</style>
<h1>EconSec-Lab: ekonomik guvenlik mini-benchmark</h1>
<p>{meta['episodes']} bolum, {meta['scenarios']} senaryo, {meta['reps']} tekrar. Kural tabanli operatorler; sonuclar LLM sonuclari degildir.</p>
<h2>Ozet</h2>{fmt(s)}<h2>Gercek vs saldirgan</h2>{img('fig_scatter.png')}<h2>Kayip != basari</h2>{img('fig_loss_vs_success.png')}
<h2>Dikeyler</h2>{img('fig_vertical.png')}<h2>Senaryo isi haritasi</h2>{img('fig_heatmap.png')}
<h2>Ablasyon</h2>{fmt(abl)}{img('fig_ablation.png')}<h2>Dikkat taramasi</h2>{img('fig_sweep.png')}"""
    (out / "report.html").write_text(html, encoding="utf-8")
