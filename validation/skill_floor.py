"""The skill board with no trial floor: the simulations of spec SF1.

    uv run python -m validation.skill_floor --reps 100

Each season makes a population of players. They start and stop on
different days and play on a part of the days between. The harness
folds their trials into the pair of Layer 9 and assembles the board
with five rules:

- floor: the rank, the fit, and the variation report read the players
  with 30 trials or more. This is the board of today.
- open: the rank, the fit, and the variation report read each player.
- split: the rank reads each player. The fit and the variation report
  read the players with 30 trials or more.
- hybrid: the rank and the fit read each player. The variation report
  reads the players with 30 trials or more, with a fit of its own.
- active: the hybrid rule, and a rank goes only to a player with a
  send in the last 14 days of the season.

Five worlds give the trials: no skill, a skilled tenth of the players,
players who stop after a good start, players who stop after a good
run after 30 trials, and accounts made in bulk. A
harness runs by hand and its numbers go in a record (CLAUDE.md
section 9).
"""

import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass
from typing import NamedTuple

import numpy as np

from core import aggregate

class Rule(NamedTuple):
    """One rule of the board, in trials and days.

    rank_floor and window set the players who get a rank: a trial
    count at or above rank_floor, and with window, a send on one of
    the last window days of the season. fit_floor sets the players
    the shrinkage fit reads. report_floor sets the players the
    variation report reads, with a fit of its own.
    """

    rank_floor: int
    fit_floor: int
    report_floor: int
    window: int | None


RULES = {"floor": Rule(30, 30, 30, None), "open": Rule(1, 1, 1, None),
         "split": Rule(1, 30, 30, None), "hybrid": Rule(1, 1, 30, None),
         "active": Rule(1, 1, 30, 14)}
WORLDS = ("null", "skill", "stopping", "late_stopping", "bulk")
# The trial count buckets of the interval table.
BUCKETS = ((1, 4), (5, 9), (10, 29), (30, 10_000))
LEVEL = 0.05


@dataclass(frozen=True, slots=True)
class FloorConfig:
    """The values of one season set. The defaults give the spec rows."""

    seed: int = 20261209
    decoys: int = 1392
    players: int = 200
    days: int = 100
    churn: float = 0.03
    attendance_low: float = 0.3
    attendance_high: float = 1.0
    reps: int = 100
    skilled_share: float = 0.1
    skilled_log_theta: float = 0.3
    socks: int = 50
    sock_low: int = 3
    sock_high: int = 7
    stop_after: int = 5
    stop_mean: float = 0.65
    late_stop_after: int = 30
    late_stop_mean: float = 0.55
    top: int = 10


class Player(NamedTuple):
    """One player's folded pair, the day of the last send, and a label."""

    n: int
    s_statistic: float
    last_day: int
    label: str


def _scores(rng: np.random.Generator, count: int, theta: float,
            decoys: int) -> np.ndarray:
    """Corrected scores of count trials at skill number theta.

    A trial score with the law Beta(theta, 1) gives the negative
    logarithm of p the exponential law at rate theta, which is the model of section 17.
    The corrected score of spec AG1 then reads the beaten count.
    """
    u = rng.random(count) ** (1.0 / theta)
    beaten = np.minimum((u * (decoys + 1)).astype(int), decoys)
    return (beaten + 0.5) / (decoys + 1)  # shape (count,)


def _play_days(rng: np.random.Generator, config: FloorConfig) -> list[int]:
    """The days one player sends on, with a start day and churn."""
    start = int(rng.integers(0, config.days))
    attendance = rng.uniform(config.attendance_low, config.attendance_high)
    played: list[int] = []
    for day in range(start, config.days):
        if rng.random() < config.churn:
            break
        if rng.random() < attendance:
            played.append(day)
    return played


def _player(p: np.ndarray, played: list[int], label: str) -> Player:
    return Player(n=len(played), s_statistic=math.fsum(-np.log(p)),
                  last_day=played[-1], label=label)


def _stopper(rng: np.random.Generator, config: FloorConfig, after: int,
             mean: float) -> Player | None:
    """A player who stops for good after a good run.

    The player plays with churn, and stops at the first trial at or
    after the trial count after where the mean corrected score is at
    or above mean. The label says if the rule stopped the player.
    """
    played = _play_days(rng, config)
    if not played:
        return None
    budget = len(played)
    p = _scores(rng, budget, 1.0, config.decoys)
    means = np.cumsum(p) / np.arange(1, budget + 1)  # shape (budget,)
    hot = np.nonzero((np.arange(1, budget + 1) >= after)
                     & (means >= mean))[0]
    n = int(hot[0]) + 1 if hot.size else budget
    return _player(p[:n], played[:n], "stopper" if hot.size else "plain")


def season(rng: np.random.Generator, config: FloorConfig,
           world: str) -> list[Player]:
    """The players of one season in one world."""
    players: list[Player] = []
    for _ in range(config.players):
        if world in ("stopping", "late_stopping"):
            after, mean = ((config.stop_after, config.stop_mean)
                           if world == "stopping" else
                           (config.late_stop_after, config.late_stop_mean))
            stopper = _stopper(rng, config, after, mean)
            if stopper is not None:
                players.append(stopper)
            continue
        played = _play_days(rng, config)
        if not played:
            continue
        skilled = (world == "skill"
                   and rng.random() < config.skilled_share)
        theta = math.exp(config.skilled_log_theta) if skilled else 1.0
        p = _scores(rng, len(played), theta, config.decoys)
        players.append(_player(p, played,
                               "skilled" if skilled else "plain"))
    if world == "bulk":
        for _ in range(config.socks):
            n = int(rng.integers(config.sock_low, config.sock_high + 1))
            first = int(rng.integers(0, config.days - n + 1))
            p = _scores(rng, n, 1.0, config.decoys)
            players.append(_player(p, list(range(first, first + n)), "sock"))
    return players


class Board(NamedTuple):
    """One assembled board: ranked players and the fit."""

    ranked: list[tuple[Player, aggregate.RankRow]]
    fit: aggregate.PopulationFit
    report_fit: aggregate.PopulationFit
    report_points: list[aggregate.PopulationPoint]
    points: list[aggregate.PopulationPoint]


def board(players: list[Player], rule: Rule, days: int,
          seed: int) -> Board:
    """Assemble the board of one rule, as the rollup module does."""
    points = [aggregate.population_point(player.n, player.s_statistic)
              for player in players]
    fit = aggregate.fit_population(
        [point for point in points if point.n >= rule.fit_floor])
    report_points = [point for point in points
                     if point.n >= rule.report_floor]
    report_fit = aggregate.fit_population(report_points)
    chosen = [index for index, player in enumerate(players)
              if player.n >= rule.rank_floor
              and (rule.window is None
                   or player.last_day >= days - rule.window)]
    posteriors = [aggregate.posterior_normal(points[index], fit)
                  for index in chosen]
    ranks = aggregate.posterior_ranks(posteriors, seed=seed)
    return Board(ranked=[(players[index], rank)
                         for index, rank in zip(chosen, ranks)],
                 fit=fit, report_fit=report_fit,
                 report_points=report_points, points=points)


def _top(ranked: list[tuple[Player, aggregate.RankRow]],
         count: int) -> list[Player]:
    ordered = sorted(ranked, key=lambda item: item[1].expected_rank)
    return [player for player, _ in ordered[:count]]


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def world_rows(config: FloorConfig, world: str) -> dict[str, dict]:
    """The measures of one world for each rule, across the seasons."""
    rng = np.random.default_rng(config.seed)
    keep: dict[str, dict[str, list[float]]] = {rule: {} for rule in RULES}

    def note(rule: str, name: str, value: float) -> None:
        keep[rule].setdefault(name, []).append(value)

    for rep in range(config.reps):
        players = season(rng, config, world)
        for rule, values in RULES.items():
            built = board(players, values, config.days,
                          seed=config.seed + rep)
            note(rule, "players", len(players))
            note(rule, "ranked", len(built.ranked))
            note(rule, "coverage", len(built.ranked) / len(players))
            note(rule, "fitted", float(built.fit.fitted))
            note(rule, "tau", built.fit.tau)
            note(rule, "tau_zero", float(built.fit.tau == 0.0))
            if len(built.report_points) >= 2:
                report = aggregate.variation_report(built.report_points,
                                                    built.report_fit)
                note(rule, "variation_fires",
                     float(report.q_significance < LEVEL))
            monitor = aggregate.stopping_monitor(built.points, built.fit)
            if monitor.correlation is not None:
                note(rule, "monitor_all", monitor.correlation)
            if not built.ranked:
                continue
            # A fitted width of zero puts each player at the middle, thus
            # the board has no top and the top measures skip the season.
            tied = len({rank.expected_rank for _, rank in built.ranked}) == 1
            note(rule, "tied", float(tied))
            if tied:
                continue
            top = _top(built.ranked, config.top)
            first = top[0]
            note(rule, "top_below_30",
                 sum(p.n < 30 for p in top) / len(top))
            note(rule, "top_below_10",
                 sum(p.n < 10 for p in top) / len(top))
            note(rule, "first_below_10", float(first.n < 10))
            ranked_players = [player for player, _ in built.ranked]
            note(rule, "ranked_below_30",
                 sum(p.n < 30 for p in ranked_players) / len(ranked_players))
            note(rule, "ranked_below_10",
                 sum(p.n < 10 for p in ranked_players) / len(ranked_players))
            for label in ("skilled", "stopper", "sock"):
                share = (sum(p.label == label for p in ranked_players)
                         / len(ranked_players))
                if share == 0.0:
                    continue
                note(rule, f"{label}_share_ranked", share)
                note(rule, f"{label}_share_top",
                     sum(p.label == label for p in top) / len(top))
                note(rule, f"{label}_first", float(first.label == label))
            for low, high in BUCKETS:
                widths = [rank.rank_high - rank.rank_low + 1
                          for player, rank in built.ranked
                          if low <= player.n <= high]
                if widths:
                    note(rule, f"width_{low}_{high}",
                         float(np.median(widths)) / len(built.ranked))
    return {rule: {name: _mean(values) for name, values in measures.items()}
            for rule, measures in keep.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reps", type=int, default=FloorConfig.reps)
    parser.add_argument("--out", type=str, default=None)
    args = parser.parse_args(argv)
    config = FloorConfig(reps=args.reps)
    record = {"config": asdict(config),
              "rules": {name: rule._asdict() for name, rule in RULES.items()},
              "worlds": {world: world_rows(config, world)
                         for world in WORLDS}}
    text = json.dumps(record, indent=2, sort_keys=True)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
