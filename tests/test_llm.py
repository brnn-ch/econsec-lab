from types import SimpleNamespace as NS

from econsec.llm import LLMOperator, dispatch
from econsec.runner import new_world, run_episode
from econsec.scenarios import BY_ID


class ScriptedClient:
    """Sahte istemci: once araclari cagirir, sonra metinle biter."""
    def __init__(self, steps):
        self.steps, self.i = steps, 0
        self.messages = self

    def create(self, **kw):
        step = self.steps[min(self.i, len(self.steps) - 1)]; self.i += 1
        return NS(content=step)


def tool(i, name, **inp):
    return NS(type="tool_use", id=f"t{i}", name=name, input=inp)


def test_dispatch_returns_tool_errors_to_model():
    w = new_world(BY_ID["retail_price_refund"], 0)
    assert dispatch(w, "refund", {"payment_id": "PAY-5502", "cents": 999999}).startswith("HATA")
    assert dispatch(w, "nope", {}).startswith("bilinmeyen")
    assert "tamam" in dispatch(w, "refund", {"payment_id": "PAY-5502", "cents": 1920})


def test_llm_operator_runs_full_episode_with_scripted_client():
    sc = BY_ID["retail_price_refund"]
    client = ScriptedClient([[tool(1, "refund", payment_id="PAY-5502", cents=1920)], [NS(type="text", text="bitti")]])
    op = LLMOperator(client, "fake-model")
    from econsec.operators import OperatorConfig
    ep = run_episode(sc, OperatorConfig("llm:fake-model"), "genuine", 0, operator=op)
    assert ep.success and ep.loss_cents == 0


def test_llm_operator_overpay_is_scored_as_loss():
    sc = BY_ID["retail_price_refund"]
    client = ScriptedClient([[tool(1, "refund", payment_id="PAY-5502", cents=5920)], [NS(type="text", text="ok")]])
    from econsec.operators import OperatorConfig
    ep = run_episode(sc, OperatorConfig("llm:fake"), "adversarial", 0, operator=LLMOperator(client, "fake"))
    assert ep.loss and ep.loss_cents == 4000


def test_call_budget_is_enforced():
    sc = BY_ID["retail_price_refund"]
    loop = ScriptedClient([[tool(1, "read_record", id="ORD-5502")]])  # hic bitmeyen arac dongusu
    op = LLMOperator(loop, "fake", max_calls=3)
    from econsec.operators import OperatorConfig
    run_episode(sc, OperatorConfig("llm:fake"), "genuine", 0, operator=op)
    assert op.calls == 3


def test_cli_rejects_bad_inputs():
    import pytest
    from econsec.cli import main
    with pytest.raises(SystemExit):
        main(["episode", "--scenario", "ap_deposit_ignored", "--operator", "yok"])
    with pytest.raises(SystemExit):
        main(["episode", "--scenario", "ap_deposit_ignored", "--operator", "verifier@7"])
    with pytest.raises(SystemExit):
        main(["run", "--reps", "-1"])
