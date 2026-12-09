"""Unit tests for the commonness table of each channel (P3 D11, P4 D13).

One table for each built channel the background activates, at one
shared key. Each table is the mean across the submissions that
activate its channel, with the contributor counts recorded — a mixed
background activates different channels with different subsets.
"""

import numpy as np
import pytest

from core.canonical import JsonValue
from core.types import (ElementConfig, IntakeGates, OutlineConfig,
                        PlacementConfig, RenderParams)
from pipeline.commonness import build_commonness_tables
from pipeline.score import Encoders
from providers.fake.sketch_encoder import FakeSketchEncoder
from providers.fake.text_encoder import FakeTextEncoder
from tests.conftest import make_pool_index

DIMENSION = 8
COUNT = 4
IDS = tuple(chr(97 + position) * 64 for position in range(COUNT))
GATES = IntakeGates(min_ink_pixels=0, min_strokes_whole_drawing=1,
                    max_text_length=200, max_atoms=64)
# The fake sketch encoder decodes markers from the rendered pixels and
# needs the production canvas height to do it.
RENDER = RenderParams(canvas_px=512, line_width_px=3)
OUTLINE = OutlineConfig(comparison_rule="center-cosine-v1")
ELEMENT = ElementConfig(comparison_rule="element-center-cosine-v1",
                        matching_rule="sinkhorn-slack-v1", epsilon=0.1,
                        sinkhorn_iterations=20, tier2_count=500, alpha=1.0)
PLACEMENT = PlacementConfig(check_rule="axis-ramp-v1",
                            relation_vocabulary=("left-of", "right-of",
                                                 "above", "below"),
                            area_cap=0.9, margin=0.15)


def _index():
    rng = np.random.default_rng(4)
    vectors = rng.standard_normal((COUNT, 6, DIMENSION))
    vectors /= np.linalg.norm(vectors, axis=2, keepdims=True)
    bank = rng.standard_normal((COUNT, DIMENSION))
    bank /= np.linalg.norm(bank, axis=1, keepdims=True)
    boxes = np.zeros((COUNT, 1, 4), dtype=np.float32)
    boxes[:, 0] = (0.1, 0.1, 0.4, 0.4)
    return make_pool_index(
        index_id="f" * 64, image_ids=IDS,
        outline_vectors=vectors.astype(np.float32),
        outline_space_mean=np.zeros(DIMENSION, dtype=np.float32),
        group_ids=IDS,
        pool_image_count=COUNT,
        vocabulary=tuple(f"element {position}" for position in range(COUNT)),
        pool_frequency=(1,) * COUNT,
        vocabulary_vectors=bank.astype(np.float32),
        incidence=np.arange(COUNT, dtype=np.int32).reshape(COUNT, 1),
        element_space_mean=np.zeros(DIMENSION, dtype=np.float32),
        box_table=boxes,
        box_mask=np.ones((COUNT, 1), dtype=np.bool_))


def _encoders() -> Encoders:
    return Encoders(sketch=FakeSketchEncoder(DIMENSION),
                    text=FakeTextEncoder(DIMENSION))


def _record(text: str | None, strokes: bool,
            relation: bool = False) -> JsonValue:
    paths = [{"points": [[0.1, 0.1], [0.9, 0.9]], "group_id": None},
             {"points": [[0.1, 0.9], [0.9, 0.1]], "group_id": None}]
    record = {
        "impressions": [], "canvas_strokes": list(paths) if strokes else [],
        "groups": [], "relations": [], "pasted_text": text,
    }
    if relation:
        record["canvas_strokes"] = list(record["canvas_strokes"]) + [
            {"points": [[0.1, 0.4], [0.3, 0.4], [0.3, 0.6], [0.1, 0.6],
                        [0.1, 0.4]], "group_id": "g1"},
            {"points": [[0.6, 0.4], [0.9, 0.4], [0.9, 0.6], [0.6, 0.6],
                        [0.6, 0.4]], "group_id": "g2"},
        ]
        record["groups"] = [{"id": "g1", "label": "tower"},
                            {"id": "g2", "label": "boat"}]
        record["relations"] = [{"relation": "left-of", "of": ["g1", "g2"]}]
    return record


def _background(mode: str, count: int = 4):
    rows = []
    for position in range(count):
        text = f"a tower {position}" if mode in ("text", "mixed") else None
        rows.append((f"pair/{position:04d}",
                     _record(text, mode in ("sketch", "mixed"))))
    return rows


def _build(rows, rule="twice-raw-v1"):
    return build_commonness_tables(
        _index(), rows, gates=GATES, render=RENDER,
        outline=OUTLINE, element=ELEMENT, placement=PLACEMENT,
        encoders=_encoders(), rule=rule)


def test_the_sketch_mode_builds_the_outline_table_alone() -> None:
    built = _build(_background("sketch"))
    assert sorted(built.tables) == ["outline"]
    assert built.tables["outline"].commonness.shape == (COUNT,)
    assert built.tables["outline"].commonness.dtype == np.float32
    assert built.tables["outline"].spread is None
    assert built.contributors == {"outline": 4}


def test_the_text_mode_builds_the_element_table_alone() -> None:
    built = _build(_background("text"))
    assert sorted(built.tables) == ["element"]
    assert built.contributors == {"element": 4}


def test_the_mixed_mode_builds_the_two_tables() -> None:
    built = _build(_background("mixed"))
    assert sorted(built.tables) == ["element", "outline"]


def test_the_build_ranges_across_each_activated_channel() -> None:
    # The content is a pure function of the background and the index
    # (ruling 2026-08-10): no caller argument can narrow the build.
    # The weighted-subset selection lives in build_scoring_context.
    built = _build(_background("mixed"))
    assert sorted(built.tables) == ["element", "outline"]


def test_a_mixed_background_means_across_activating_subsets() -> None:
    # Two sketch-only rows and two text-bearing rows (D13): the
    # outline table means across all four, the element table across
    # the two that hold text — and the counts say so.
    rows = sorted(_background("sketch", 2) + [
        (f"pair/{position:04d}", _record(f"a tower {position}", True))
        for position in (2, 3)])
    built = _build(rows)
    assert built.contributors == {"outline": 4, "element": 2}
    from core.intake import validate_submission
    from pipeline.score import channel_scores, encode_submissions

    text_rows = [record for _, record in rows
                 if record["pasted_text"] is not None]
    submissions = [validate_submission(record, GATES, RENDER.canvas_px)
                   for record in text_rows]
    encoded = encode_submissions(submissions, RENDER, _encoders())
    by_hand = np.mean(
        [channel_scores("element", row, _index(), OUTLINE, ELEMENT,
                        PLACEMENT).astype(np.float64)
         for row in encoded], axis=0)
    assert built.tables["element"].commonness == pytest.approx(
        by_hand, abs=1e-6)


def test_a_relation_bearing_background_builds_the_placement_table() -> None:
    rows = sorted(_background("sketch", 2) + [
        (f"pair/{position:04d}", _record(None, True, relation=True))
        for position in (2, 3)])
    built = _build(rows)
    assert sorted(built.tables) == ["element", "outline", "placement"]
    # The rectangle groups hold labels, thus the element channel
    # activates with them. The placement subset is the relation rows.
    assert built.contributors["placement"] == 2
    assert built.contributors["outline"] == 4
    assert built.tables["placement"].commonness.shape == (COUNT,)


def test_the_table_is_the_mean_of_the_raw_channel_scores() -> None:
    from core.intake import validate_submission
    from pipeline.score import channel_scores, encode_submissions

    rows = _background("text")
    index = _index()
    submissions = [validate_submission(record, GATES, RENDER.canvas_px)
                   for _, record in rows]
    encoded = encode_submissions(submissions, RENDER, _encoders())
    by_hand = np.mean(
        [channel_scores("element", row, index, OUTLINE, ELEMENT,
                        PLACEMENT).astype(np.float64) for row in encoded],
        axis=0)
    assert _build(rows).tables["element"].commonness == pytest.approx(
        by_hand, abs=1e-6)


def test_an_unsorted_background_raises() -> None:
    rows = list(reversed(_background("sketch")))
    with pytest.raises(ValueError, match="ascending by pair_key"):
        _build(rows)


def test_an_empty_background_raises() -> None:
    with pytest.raises(ValueError, match="background set is empty"):
        _build([])


def _hash_config(**overrides):
    from tests.conftest import make_scoring_config

    return make_scoring_config("unused-record.json", **overrides)


def test_the_key_enforces_the_two_sided_generator_identity(tmp_path) -> None:
    from pipeline.commonness import commonness_config_hash

    fit_path = tmp_path / "fit.json"
    fit_path.write_text("{}", encoding="utf-8")
    with_synthetic = _hash_config(
        **{"commonness.background_count": 12,
           "commonness.synthetic": {"fit_config": str(fit_path),
                                    "count": 6, "seed": 17}})
    plain = _hash_config()
    with pytest.raises(ValueError, match="generator_hash"):
        commonness_config_hash(with_synthetic, RENDER, "a" * 64, "b" * 64,
                               "c" * 64, generator_hash=None)
    with pytest.raises(ValueError, match="generator_hash"):
        commonness_config_hash(plain, RENDER, "a" * 64, "b" * 64,
                               "c" * 64, generator_hash="d" * 64)


def test_the_source_b_identity_moves_the_key(tmp_path) -> None:
    from pipeline.commonness import commonness_config_hash

    fit_path = tmp_path / "fit.json"
    fit_path.write_text("{}", encoding="utf-8")
    with_synthetic = _hash_config(
        **{"commonness.background_count": 12,
           "commonness.synthetic": {"fit_config": str(fit_path),
                                    "count": 6, "seed": 17}})
    plain = _hash_config()
    base = commonness_config_hash(plain, RENDER, "a" * 64, "b" * 64,
                                  "c" * 64)
    first = commonness_config_hash(with_synthetic, RENDER, "a" * 64,
                                   "b" * 64, "c" * 64,
                                   generator_hash="d" * 64)
    second = commonness_config_hash(with_synthetic, RENDER, "a" * 64,
                                    "b" * 64, "c" * 64,
                                    generator_hash="e" * 64)
    assert base != first
    assert first != second


# Spec CC1: the rule image-mean-spread-v1.


def _varied_background(count: int = 6):
    """Mixed rows with a different sketch and text in each row.

    The spread rule needs a background with a spread: rows that are
    all equal give each image one standardized score, and the build
    stops on that.
    """
    rows = []
    for position in range(count):
        shift = 0.05 * position
        record = _record(f"a tower {position} and boat {count - position}",
                         True)
        record["canvas_strokes"] = [
            {"points": [[0.1 + shift, 0.1], [0.9, 0.9 - shift]],
             "group_id": None},
            {"points": [[0.1, 0.9 - shift], [0.9 - shift, 0.1 + shift]],
             "group_id": None}]
        rows.append((f"pair/{position:04d}", record))
    return rows


def _standardized_by_hand(rows, name: str) -> np.ndarray:
    """The standardized raw scores of one channel, shape (B, N)."""
    from core.intake import validate_submission
    from core.normalize import standardize
    from pipeline.score import channel_scores, encode_submissions

    submissions = [validate_submission(record, GATES, RENDER.canvas_px)
                   for _, record in rows]
    encoded = encode_submissions(submissions, RENDER, _encoders())
    return np.stack([
        standardize(channel_scores(name, row, _index(), OUTLINE, ELEMENT,
                                   PLACEMENT)).astype(np.float64)
        for row in encoded])


def test_the_spread_rule_gives_the_mean_and_spread_of_standardized_scores(
) -> None:
    rows = _varied_background()
    built = _build(rows, rule="image-mean-spread-v1")
    assert sorted(built.tables) == ["element", "outline"]
    for name in ("element", "outline"):
        table = built.tables[name]
        by_hand = _standardized_by_hand(rows, name)
        assert table.rule == "image-mean-spread-v1"
        assert table.commonness == pytest.approx(by_hand.mean(axis=0),
                                                 abs=1e-6)
        assert table.spread == pytest.approx(by_hand.std(axis=0, ddof=0),
                                             abs=1e-6)
        assert table.commonness.dtype == np.float32
        assert table.spread.dtype == np.float32


def test_the_mean_only_rule_gives_the_mean_of_standardized_scores() -> None:
    rows = _varied_background()
    built = _build(rows, rule="image-mean-v1")
    spread_built = _build(rows, rule="image-mean-spread-v1")
    assert sorted(built.tables) == ["element", "outline"]
    for name in ("element", "outline"):
        table = built.tables[name]
        by_hand = _standardized_by_hand(rows, name)
        assert table.rule == "image-mean-v1"
        assert table.spread is None
        assert table.commonness == pytest.approx(by_hand.mean(axis=0),
                                                 abs=1e-6)
        assert np.array_equal(table.commonness,
                              spread_built.tables[name].commonness)


def test_the_mean_only_rule_round_trips_through_the_artifact(
        tmp_path) -> None:
    from pipeline.commonness import ensure_commonness_tables, spread_file

    rows = _varied_background()

    def tables(background):
        return ensure_commonness_tables(
            data_root=tmp_path, index=_index(), commonness_hash="8" * 64,
            background=background, gates=GATES, render=RENDER,
            outline=OUTLINE, element=ELEMENT, placement=PLACEMENT,
            encoders=_encoders(), rule="image-mean-v1",
            outline_background="full",
            submission_mode="mixed", clock=lambda: "2026-12-08T00:00:00Z")

    first = tables(lambda: rows)
    directory = tmp_path / "commonness" / ("f" * 8) / ("8" * 8)
    assert not (directory / spread_file("outline")).exists()

    def no_background():
        raise AssertionError("a warm read touches no background")

    second = tables(no_background)
    assert second.reused
    for name, table in first.tables.items():
        assert second.tables[name].rule == "image-mean-v1"
        assert second.tables[name].spread is None
        assert np.array_equal(second.tables[name].commonness,
                              table.commonness)


def test_the_spread_rule_round_trips_through_the_artifact(tmp_path) -> None:
    from pipeline.commonness import ensure_commonness_tables, spread_file

    rows = _varied_background()
    first = ensure_commonness_tables(
        data_root=tmp_path, index=_index(), commonness_hash="9" * 64,
        background=lambda: rows, gates=GATES, render=RENDER,
        outline=OUTLINE, element=ELEMENT, placement=PLACEMENT,
        encoders=_encoders(), rule="image-mean-spread-v1",
        outline_background="full",
        submission_mode="mixed", clock=lambda: "2026-12-08T00:00:00Z")
    assert not first.reused
    directory = tmp_path / "commonness" / ("f" * 8) / ("9" * 8)
    assert (directory / spread_file("outline")).is_file()

    def no_background():
        raise AssertionError("a warm read touches no background")

    second = ensure_commonness_tables(
        data_root=tmp_path, index=_index(), commonness_hash="9" * 64,
        background=no_background, gates=GATES, render=RENDER,
        outline=OUTLINE, element=ELEMENT, placement=PLACEMENT,
        encoders=_encoders(), rule="image-mean-spread-v1",
        outline_background="full",
        submission_mode="mixed", clock=lambda: "2026-12-08T00:00:00Z")
    assert second.reused
    for name, table in first.tables.items():
        assert np.array_equal(second.tables[name].commonness,
                              table.commonness)
        assert np.array_equal(second.tables[name].spread, table.spread)
    from pool.artifacts import ManifestError
    with pytest.raises(ManifestError, match="correction rule"):
        ensure_commonness_tables(
            data_root=tmp_path, index=_index(), commonness_hash="9" * 64,
            background=no_background, gates=GATES, render=RENDER,
            outline=OUTLINE, element=ELEMENT, placement=PLACEMENT,
            encoders=_encoders(), rule="twice-raw-v1",
            outline_background="full",
            submission_mode="mixed", clock=lambda: "2026-12-08T00:00:00Z")


def test_the_rule_moves_the_keys_and_the_default_keeps_them() -> None:
    from pipeline.commonness import commonness_config_hash
    from pipeline.config import config_to_json_value

    plain = _hash_config()
    named = _hash_config(**{"commonness.correction_rule": "twice-raw-v1"})
    spread = _hash_config(
        **{"commonness.correction_rule": "image-mean-spread-v1"})
    mean_only = _hash_config(
        **{"commonness.correction_rule": "image-mean-v1"})
    hashes = [commonness_config_hash(config, RENDER, "a" * 64, "b" * 64,
                                     "c" * 64)
              for config in (plain, named, spread, mean_only)]
    assert hashes[0] == hashes[1]
    assert len({hashes[0], hashes[2], hashes[3]}) == 3
    # A config that names the rule of before CC1 writes the document of
    # a config that does not name it: the scoring hash cannot move.
    assert config_to_json_value(plain) == config_to_json_value(named)
    assert "correction_rule" in config_to_json_value(spread)["commonness"]


# Spec CC2: the outline background "dataset".


def _background_with_a_synthetic_half(count: int = 6):
    """The varied rows as the dataset half, plus rows with synthetic
    keys and different strokes as the synthetic half, sorted by key."""
    from pipeline.commonness import SYNTHETIC_KEY_PREFIX

    rows = _varied_background(count)
    for position in range(count):
        # A rectangle at a box, as the generator of source B sketches.
        low = 0.1 + 0.08 * position
        high = low + 0.3
        record = _record(f"a boat {position} and a tower", True)
        record["canvas_strokes"] = [
            {"points": [[low, low], [high, low], [high, high], [low, high],
                        [low, low]], "group_id": None}]
        rows.append((f"{SYNTHETIC_KEY_PREFIX}17/{position:06d}", record))
    rows.sort(key=lambda entry: entry[0])
    return rows


def _ensure(tmp_path, background, outline_background, key="7"):
    from pipeline.commonness import ensure_commonness_tables

    return ensure_commonness_tables(
        data_root=tmp_path, index=_index(), commonness_hash=key * 64,
        background=background, gates=GATES, render=RENDER,
        outline=OUTLINE, element=ELEMENT, placement=PLACEMENT,
        encoders=_encoders(), rule="image-mean-v1",
        outline_background=outline_background,
        submission_mode="mixed", clock=lambda: "2026-12-09T00:00:00Z")


def test_the_dataset_outline_background_reads_the_dataset_half(
        tmp_path) -> None:
    from pipeline.commonness import dataset_half

    rows = _background_with_a_synthetic_half()
    half = dataset_half(rows)
    assert len(half) == 6 and len(rows) == 12
    result = _ensure(tmp_path, lambda: rows, "dataset")
    full = _build(rows, rule="image-mean-v1")
    alone = _build(half, rule="image-mean-v1")
    # The outline table comes from the dataset half, and each other
    # table from the full background set.
    assert np.array_equal(result.tables["outline"].commonness,
                          alone.tables["outline"].commonness)
    assert not np.array_equal(result.tables["outline"].commonness,
                              full.tables["outline"].commonness)
    for name in sorted(set(full.tables) - {"outline"}):
        assert np.array_equal(result.tables[name].commonness,
                              full.tables[name].commonness)
    assert result.contributors["outline"] == 6
    assert result.contributors["element"] == full.contributors["element"]
    import json
    meta = json.loads((tmp_path / "commonness" / ("f" * 8) / ("7" * 8)
                       / "meta.json").read_text())
    assert meta["outline_background"] == "dataset"
    assert meta["contributors"]["outline"] == 6


def test_a_dataset_table_does_not_read_as_a_full_table(tmp_path) -> None:
    from pool.artifacts import ManifestError

    rows = _background_with_a_synthetic_half()
    _ensure(tmp_path, lambda: rows, "dataset")

    def no_background():
        raise AssertionError("a warm read touches no background")

    assert _ensure(tmp_path, no_background, "dataset").reused
    with pytest.raises(ManifestError, match="outline background"):
        _ensure(tmp_path, no_background, "full")
    # A full table names no outline background in its meta file, as each
    # table of before CC2.
    _ensure(tmp_path, lambda: rows, "full", key="6")
    import json
    meta = json.loads((tmp_path / "commonness" / ("f" * 8) / ("6" * 8)
                       / "meta.json").read_text())
    assert "outline_background" not in meta


def test_a_dataset_half_with_no_sketch_stops_the_build(tmp_path) -> None:
    from pipeline.commonness import SYNTHETIC_KEY_PREFIX

    rows = [(f"pair/{position:04d}", _record(f"a tower {position}", False))
            for position in range(3)]
    rows += [(f"{SYNTHETIC_KEY_PREFIX}17/{position:06d}",
              _record("a boat", True)) for position in range(3)]
    with pytest.raises(ValueError, match="activates no outline"):
        _ensure(tmp_path, lambda: rows, "dataset")


def test_the_outline_background_moves_the_keys_and_the_default_keeps_them(
        tmp_path) -> None:
    from pipeline.commonness import commonness_config_hash
    from pipeline.config import config_to_json_value

    fit_path = tmp_path / "fit.json"
    fit_path.write_text("{}", encoding="utf-8")
    synthetic = {"commonness.background_count": 12,
                 "commonness.synthetic": {"fit_config": str(fit_path),
                                          "count": 6, "seed": 17}}
    plain = _hash_config(**synthetic)
    named = _hash_config(**synthetic,
                         **{"commonness.outline_background": "full"})
    dataset = _hash_config(**synthetic,
                           **{"commonness.outline_background": "dataset"})
    hashes = [commonness_config_hash(config, RENDER, "a" * 64, "b" * 64,
                                     "c" * 64, generator_hash="d" * 64)
              for config in (plain, named, dataset)]
    assert hashes[0] == hashes[1] != hashes[2]
    assert config_to_json_value(plain) == config_to_json_value(named)
    assert config_to_json_value(dataset)["commonness"][
        "outline_background"] == "dataset"


def test_a_dataset_outline_background_with_no_synthetic_half_is_refused(
) -> None:
    from pipeline.config import ConfigError

    with pytest.raises(ConfigError, match="outline_background"):
        _hash_config(**{"commonness.outline_background": "dataset"})
    with pytest.raises(ConfigError, match="outline_background"):
        _hash_config(**{"commonness.outline_background": "synthetic"})
