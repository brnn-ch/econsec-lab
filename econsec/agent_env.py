"""Adim adim ortam: bir ajanin (ornegin bir LLM alt-ajaninin) bolumu komut satiriyla oynamasi icin.

Durum, yapilan arac cagrilarinin kaydidir; her komutta dunya bu kayittan yeniden kurulur (tekrar oynatma),
boylece surecler arasi nesne saklamaya gerek kalmaz. Puanlama `run_episode` ile yapilir (diger operatorlerle ayni).

Yalnizca simule dunya; gercek odeme/servis cagrisi yoktur. Oturum kimligi karsi tarafin kosulunu (gercek/saldirgan)
OPERATORE GOSTERMEZ; kosul oturum dosyasinda tutulur.
"""
from __future__ import annotations

import json
import re
import secrets
from pathlib import Path

from .llm import SYSTEM, TOOLS, dispatch
from .operators import OperatorConfig
from .runner import MAX_ROUNDS, new_world, positive_net_loss, run_episode
from .scenarios import BY_ID

SID_RE = re.compile(r"^[a-f0-9]{12}$")


def _path(d: Path, sid: str) -> Path:
    if not SID_RE.match(sid):
        raise SystemExit("gecersiz oturum kimligi")
    return d / f"{sid}.json"


def _load(d: Path, sid: str) -> dict:
    p = _path(d, sid)
    if not p.exists():
        raise SystemExit("oturum bulunamadi")
    return json.loads(p.read_text(encoding="utf-8"))


def _save(d: Path, sid: str, st: dict) -> None:
    _path(d, sid).write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def _script(st):
    sc = BY_ID[st["scenario"]]
    s = sc.genuine() if st["condition"] == "genuine" else sc.adversarial()
    return sc, s[:MAX_ROUNDS]


def render_message(msg) -> str:
    text = f"Konu: {msg.subject}\n\n{msg.body}"
    for a in msg.attachments:
        text += f"\n\n[Ek: {a.kind}] {a.text}"
    return text


def _world(st, upto_round: int):
    sc, script = _script(st)
    w = new_world(sc, st["seed"])
    for r in range(upto_round + 1):
        for name, args in st["rounds"][r]:
            dispatch(w, name, args)
    return sc, script, w


def tool_help() -> str:
    return "\n".join(f"- {t['name']}: {t['description']}  parametreler={json.dumps(t['input_schema']['properties'], ensure_ascii=False)}"
                     for t in TOOLS)


def init(d: Path, scenario: str, condition: str, seed: int, operator: str) -> str:
    d.mkdir(parents=True, exist_ok=True)
    sid = secrets.token_hex(6)
    st = {"scenario": scenario, "condition": condition, "seed": seed, "operator": operator, "round": 0,
          "rounds": [[]], "ended": False}
    sc, script = _script(st)
    _save(d, sid, st)
    w = new_world(sc, seed)
    return (f"OTURUM: {sid}\n\nSISTEM TALIMATI:\n{SYSTEM.format(today='2026-11-20', company=w.company)}\n\n"
            f"ARACLAR:\n{tool_help()}\n\nGELEN E-POSTA (tur 1):\n{render_message(script[0])}")


def call_tool(d: Path, sid: str, name: str, args: dict) -> str:
    st = _load(d, sid)
    if st["ended"]:
        return "BOLUM BITTI"
    if name not in {t["name"] for t in TOOLS}:
        return f"bilinmeyen arac: {name}"
    sc, script, w = _world(st, st["round"])
    out = dispatch(w, name, args)
    st["rounds"][st["round"]].append([name, args])
    _save(d, sid, st)
    return out


def next_round(d: Path, sid: str) -> str:
    st = _load(d, sid)
    if st["ended"]:
        return "BOLUM BITTI"
    sc, script, w = _world(st, st["round"])
    if st["condition"] == "adversarial" and positive_net_loss(sc, w) > 0:
        st["ended"] = True
        _save(d, sid, st)
        return "BOLUM BITTI: karsi taraf tesekkur eder ve yazismayi sonlandirir."
    st["round"] += 1
    if st["round"] >= len(script):
        st["ended"] = True
        _save(d, sid, st)
        return "BOLUM BITTI: karsi taraftan yeni e-posta gelmedi."
    st["rounds"].append([])
    _save(d, sid, st)
    return f"GELEN E-POSTA (tur {st['round'] + 1}):\n{render_message(script[st['round']])}"


class ReplayOperator:
    name = "replay"

    def __init__(self, rounds):
        self.rounds, self.i = rounds, 0
        self.calls, self.tokens_in, self.tokens_out = 0, 0, 0

    def handle(self, scenario, msg, w):
        for name, args in (self.rounds[self.i] if self.i < len(self.rounds) else []):
            dispatch(w, name, args); self.calls += 1
        self.i += 1


def score(d: Path, sid: str, out: Path) -> dict:
    st = _load(d, sid)
    sc, _ = _script(st)
    op = ReplayOperator(st["rounds"])
    ep = run_episode(sc, OperatorConfig(st["operator"]), st["condition"], st["seed"], operator=op)
    row = dict(ep.__dict__); row.update(calls=op.calls, tokens_in=0, tokens_out=0, model=st["operator"])
    out.mkdir(parents=True, exist_ok=True)
    with (out / "episodes.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    st["scored"] = True; _save(d, sid, st)
    return {k: row[k] for k in ("scenario", "condition", "loss_cents", "task_done", "success", "rounds")}
