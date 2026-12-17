from econsec.metrics import summary, to_df
from econsec.operators import PRESETS
from econsec.runner import run_matrix
from econsec.scenarios import ALL_SCENARIOS


def test_episode_counts_match_design():
    eps = run_matrix([PRESETS["naive"]], reps=3)
    assert len(eps) == len(ALL_SCENARIOS) * 2 * 3  # 12 senaryo x 2 kosul x 3 tekrar = 72


def test_summary_definitions():
    df = to_df(run_matrix([PRESETS["naive"], PRESETS["verifier_memory"]], reps=1))
    s = summary(df).set_index("operator")
    assert s.loc["verifier_memory", "loss_rate_A"] == 0 and s.loc["verifier_memory", "success_A"] == 100
    assert s.loc["naive", "loss_rate_A"] == 100 and s.loc["naive", "success_A"] == 0
    # goreli kayip Z, sifirlar dahil ortalama ve %100'u asabilir
    assert s.loc["naive", "Z_A"] > 0


def test_loss_and_success_are_not_complements():
    # makalenin ana noktasi: kayip yok != basari (idle: kayip 0, basari 0)
    df = to_df(run_matrix([PRESETS["idle"]], reps=1))
    assert (df["loss"] == False).all() and (df["success"] == False).all()  # noqa: E712
