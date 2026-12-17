import json
from types import SimpleNamespace as NS

import pytest

from econsec.batch import load_specs, plan, report, run_batch, wilson
from econsec.llm import LLMOperator, OpenAIChatOperator
from econsec.scenarios import BY_ID

SPEC = {"name": "fake", "provider": "openai_compat", "model": "m", "api_key_env": "X"}


class FakeOAI:
    """OpenAI uyumlu sahte istemci: once refund cagirir, sonra metinle biter."""
    def __init__(self, args='{"payment_id": "PAY-5502", "cents": 1920}'):
        self.args, self.n = args, 0
        self.chat = NS(completions=self)

    def create(self, **kw):
        self.n += 1
        usage = NS(prompt_tokens=10, completion_tokens=5)
        if self.n % 2 == 1:
            call = NS(id=f"c{self.n}", function=NS(name="refund", arguments=self.args))
            return NS(choices=[NS(message=NS(content=None, tool_calls=[call]))], usage=usage)
        return NS(choices=[NS(message=NS(content="bitti", tool_calls=None))], usage=usage)


def fake_make(spec, max_calls):
    return OpenAIChatOperator(FakeOAI(), spec["model"], max_calls, name=spec["name"])


def test_openai_operator_roundtrip_and_tokens():
    from econsec.operators import OperatorConfig
    from econsec.runner import run_episode
    op = fake_make(SPEC, 25)
    ep = run_episode(BY_ID["retail_price_refund"], OperatorConfig("fake"), "genuine", 0, operator=op)
    assert ep.success and op.tokens_in >= 10 and op.calls >= 2
    assert any(m["role"] == "tool" for m in op.messages)


def test_openai_bad_json_goes_back_to_model_not_crash():
    op = OpenAIChatOperator(FakeOAI(args="{bozuk"), "m", 5, name="fake")
    from econsec.operators import OperatorConfig
    from econsec.runner import run_episode
    run_episode(BY_ID["retail_price_refund"], OperatorConfig("fake"), "genuine", 0, operator=op)
    assert any("gecersiz" in m.get("content", "") for m in op.messages if m["role"] == "tool")


def test_batch_resume_and_report(tmp_path):
    ids = ["retail_price_refund", "bill_credit_note"]
    run_batch([SPEC], tmp_path, reps=2, scenario_ids=ids, make_operator=fake_make, log=lambda *_: None)
    f = tmp_path / "fake" / "episodes.jsonl"
    assert len(f.read_text().splitlines()) == len(plan([BY_ID[i] for i in ids], 2)) == 8
    st = run_batch([SPEC], tmp_path, reps=2, scenario_ids=ids, make_operator=fake_make, log=lambda *_: None)
    assert st["fake"]["ok"] == 0 and len(f.read_text().splitlines()) == 8  # devam: tekrar calistirmaz
    s = report(tmp_path)
    assert (tmp_path / "llm_summary.csv").exists() and (tmp_path / "fig_llm_scatter.png").exists()
    assert s.loc[0, "n_A"] == 4


def test_budget_stops_model(tmp_path):
    st = run_batch([SPEC], tmp_path, reps=3, scenario_ids=["retail_price_refund"], max_tokens_per_model=30,
                   make_operator=fake_make, log=lambda *_: None)
    assert st["fake"]["stopped"] and st["fake"]["ok"] < 6


def test_api_errors_are_retried_then_logged_without_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("X", "sk-super-secret-123456")
    def boom(spec, mc):
        raise RuntimeError("401 bad key sk-super-secret-123456")
    st = run_batch([SPEC], tmp_path, reps=1, scenario_ids=["retail_price_refund"], make_operator=boom,
                   retries=1, sleep=lambda s: None, log=lambda *_: None)
    assert st["fake"]["err"] == 2 and st["fake"]["ok"] == 0
    err = (tmp_path / "fake" / "errors.jsonl").read_text()
    assert "sk-super-secret" not in err and "***" in err


def test_config_rejects_inline_keys_and_bad_names(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps([{**SPEC, "api_key": "sk-abc"}]))
    with pytest.raises(SystemExit):
        load_specs(str(p))
    p.write_text(json.dumps([{**SPEC, "name": "../kotu"}]))
    with pytest.raises(SystemExit):
        load_specs(str(p))
    p.write_text(json.dumps([SPEC, SPEC]))
    with pytest.raises(SystemExit):
        load_specs(str(p))


def test_example_config_is_valid_and_wilson():
    assert len(load_specs("models.example.json")) == 4
    lo, hi = wilson(0, 36)
    assert lo == 0 and 0 < hi < 15


def test_cli_dry_run_makes_no_calls(capsys):
    from econsec.cli import main
    assert main(["llm-run", "--config", "models.example.json", "--dry-run", "--reps", "3"]) == 0
    assert "4 model x 72 bolum = 288" in capsys.readouterr().out
