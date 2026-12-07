"""Offline tests for the cache-only transport (spec IB1 section 5)."""

from pathlib import Path

import numpy as np
import pytest

from core.canonical import sha256_hex
from providers.cache_only import (PLACEHOLDER_KEY, CacheOnlyTransport,
                                  ProviderCacheMiss)
from providers.openrouter.cache import response_cache_path, store_response
from providers.openrouter.client import (OpenRouterClient,
                                         OpenRouterClientConfig)
from providers.openrouter.embeddings import (EmbeddingSlotConfig,
                                             OpenRouterImageEncoder,
                                             OpenRouterTextEncoder)

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"test-image-payload"
DIMENSION = 4


def _client() -> OpenRouterClient:
    return OpenRouterClient(
        OpenRouterClientConfig(max_concurrency=2, requests_per_second=10_000.0,
                               timeout_seconds=5.0, retry_limit=3),
        api_key=PLACEHOLDER_KEY, transport=CacheOnlyTransport())


def _slot(name: str) -> EmbeddingSlotConfig:
    return EmbeddingSlotConfig(slot=name, model="test/embed",
                               dimension=DIMENSION, encoding_format="float")


def _fill(root: Path, config_hash: str, key: str, kind: str,
          row: list[float]) -> None:
    store_response(response_cache_path(root, config_hash, key), {
        "key": key, "config_hash": config_hash, "model": "test/embed",
        "input_kind": kind, "created_at": "2026-12-06T00:00:00+00:00",
        "embedding": row})


def test_an_empty_cache_raises_a_miss_and_sends_nothing(
        tmp_path: Path, monkeypatch) -> None:
    # A key in the environment changes nothing: the client holds the
    # placeholder, and the transport opens no socket.
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-key-that-is-not-read")
    client = _client()
    text = OpenRouterTextEncoder(_slot("text_encoder"), client, tmp_path)
    with pytest.raises(ProviderCacheMiss, match="sends no POST"):
        text.encode_texts(["a red barn"])
    image = OpenRouterImageEncoder(_slot("sketch_encoder"), client, tmp_path)
    with pytest.raises(ProviderCacheMiss, match="/embeddings"):
        image.encode_images([PNG_BYTES])
    # One try for each miss: the retry loop does not catch the error.
    assert client.post_count == 2
    assert not list(tmp_path.rglob("*.json"))
    client.close()


def test_a_filled_cache_answers_with_zero_posts(tmp_path: Path) -> None:
    client = _client()
    text = OpenRouterTextEncoder(_slot("text_encoder"), client, tmp_path)
    image = OpenRouterImageEncoder(_slot("sketch_encoder"), client, tmp_path)
    _fill(tmp_path, text.config_hash, sha256_hex("text:a red barn"), "text",
          [3.0, 0.0, 4.0, 0.0])
    _fill(tmp_path, image.config_hash, sha256_hex(PNG_BYTES), "image",
          [0.0, 2.0, 0.0, 0.0])
    rows = text.encode_texts(["a red barn"])
    assert np.allclose(rows, [[0.6, 0.0, 0.8, 0.0]])
    assert np.allclose(image.encode_images([PNG_BYTES]),
                       [[0.0, 1.0, 0.0, 0.0]])
    assert client.post_count == 0
    assert text.cache_hit_count == 1 and image.cache_hit_count == 1
    client.close()


def test_one_miss_in_a_batch_raises_and_writes_no_entry(
        tmp_path: Path) -> None:
    client = _client()
    text = OpenRouterTextEncoder(_slot("text_encoder"), client, tmp_path)
    _fill(tmp_path, text.config_hash, sha256_hex("text:a red barn"), "text",
          [3.0, 0.0, 4.0, 0.0])
    before = sorted(tmp_path.rglob("*.json"))
    with pytest.raises(ProviderCacheMiss):
        text.encode_texts(["a red barn", "a tall tree"])
    assert sorted(tmp_path.rglob("*.json")) == before
    client.close()
