"""A short version of the skill-board simulations of spec SF1 section 3."""

from validation.skill_floor import FloorConfig, world_rows

SHORT = FloorConfig(reps=20)


def test_a_short_run_does_not_get_the_first_rank() -> None:
    rows = world_rows(SHORT, "null")
    assert rows["hybrid"]["coverage"] == 1.0
    assert rows["hybrid"]["first_below_10"] < 0.10


def test_the_variation_report_stays_at_30_trials() -> None:
    # With each player in it, players who stop after a good start make
    # the report fire. At 30 trials it holds its level.
    rows = world_rows(SHORT, "stopping")
    assert rows["open"]["variation_fires"] >= 0.2
    assert rows["hybrid"]["variation_fires"] <= 0.1


def test_the_floor_moves_the_stop_and_does_not_prevent_it() -> None:
    rows = world_rows(SHORT, "late_stopping")
    assert rows["floor"]["stopper_first"] > rows["hybrid"]["stopper_first"]
