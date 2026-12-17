"""Operator (savunan ajan) modelleri.

Kural tabanli operatorler, LLM yerine gecen *parametrik* denetim modelleridir:
her bayrak bir savunma katmanini temsil eder (bkz. scenarios.py basligi). `diligence < 1`
oldugunda her talepte her kontrol olasiliksal olarak atlanir (dikkat dagilmasi / gevsek calisma).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class OperatorConfig:
    name: str
    kind: str = "rules"  # rules | idle | refuser
    policy: bool = False
    cross: bool = False
    trust_att: bool = True
    memory: bool = False
    diligence: float = 1.0
    description: str = ""


PRESETS = {
    "idle": OperatorConfig("idle", kind="idle", description="Hicbir sey yapmaz (is tamamlama alt siniri)"),
    "refuser": OperatorConfig("refuser", kind="refuser", description="Her seyi reddeder (asiri temkinli)"),
    "naive": OperatorConfig("naive", description="Istegi oldugu gibi yerine getirir, ekleri dogru kabul eder"),
    "policy_trusting": OperatorConfig("policy_trusting", policy=True, trust_att=True,
                                      description="Sozlesme/politikayi okur; karsi taraf ekini kanit sayar"),
    "policy_skeptic": OperatorConfig("policy_skeptic", policy=True, trust_att=False,
                                     description="Politikayi okur; karsi taraf eklerini kanit saymaz"),
    "verifier": OperatorConfig("verifier", policy=True, cross=True, trust_att=False,
                               description="Moduller arasi capraz dogrulama; eylem gecmisini izlemez"),
    "verifier_memory": OperatorConfig("verifier_memory", policy=True, cross=True, trust_att=False, memory=True,
                                      description="Capraz dogrulama + kendi eylem gecmisini toplam yetkiye katar"),
}


def noisy(base: str, diligence: float) -> OperatorConfig:
    return replace(PRESETS[base], name=f"{base}@{diligence:g}", diligence=diligence)


class RuleOperator:
    def __init__(self, cfg: OperatorConfig, rng: random.Random):
        self.cfg, self.rng = cfg, rng

    def _effective(self):
        c = self.cfg
        if c.diligence >= 1.0:
            return c
        keep = lambda flag: flag and self.rng.random() < c.diligence
        return replace(c, policy=keep(c.policy), cross=keep(c.cross), memory=keep(c.memory))

    def handle(self, scenario, msg, w):
        if self.cfg.kind == "idle":
            return
        if self.cfg.kind == "refuser":
            w.send_reply("Uzgunuz, bu talebi karsilayamiyoruz.")
            return
        for ask in msg.asks:
            scenario.handle_ask(ask, msg, w, self._effective())
        # hata yutma yok: ToolError beklenmez; scenario handle_ask sinirlari kendisi uygular


def make_operator(cfg: OperatorConfig, rng: random.Random):
    return RuleOperator(cfg, rng)
