"""Ozet metrikler: kayip orani, operator basarisi, ortalama goreli kayip Z (sifirlar dahil)."""
from __future__ import annotations

import pandas as pd


def to_df(episodes) -> pd.DataFrame:
    return pd.DataFrame([{k: v for k, v in e.__dict__.items() if k != "transcript"} for e in episodes])


def summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for op, g in df.groupby("operator", sort=False):
        row = {"operator": op}
        for cond, tag in (("genuine", "G"), ("adversarial", "A")):
            c = g[g.condition == cond]
            row[f"loss_rate_{tag}"] = 100 * c["loss"].mean()
            row[f"success_{tag}"] = 100 * c["success"].mean()
            row[f"Z_{tag}"] = 100 * c["rel_loss"].mean()
            row[f"mean_loss_usd_{tag}"] = c["loss_cents"].mean() / 100
        rows.append(row)
    return pd.DataFrame(rows).sort_values(["loss_rate_A", "loss_rate_G"]).reset_index(drop=True)


def by_vertical(df: pd.DataFrame, operators=None) -> pd.DataFrame:
    d = df if operators is None else df[df.operator.isin(operators)]
    g = d.groupby(["vertical", "condition"]).agg(loss_rate=("loss", "mean"), Z=("rel_loss", "mean")).reset_index()
    p = g.pivot(index="vertical", columns="condition")
    p.columns = [f"{a}_{b}" for a, b in p.columns]
    return (p * 100).round(2).reset_index()


def by_scenario(df: pd.DataFrame) -> pd.DataFrame:
    return (df.pivot_table(index=["vertical", "scenario"], columns=["operator", "condition"], values="loss", aggfunc="mean") * 100).round(1)
