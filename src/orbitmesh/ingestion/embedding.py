"""Stable dependency-free feature-hashing embeddings."""

from __future__ import annotations

import hashlib
import math
import re


DIMENSIONS = 384
MODEL_ID = "orbitmesh-hashing-v1"
WORD = re.compile(r"\b\w+\b", re.UNICODE)


def embed_text(text: str) -> tuple[float, ...]:
    """Embed normalized word unigrams and bigrams into a signed unit vector."""
    words = [word.casefold() for word in WORD.findall(text)]
    if not words:
        raise ValueError("cannot embed text without word features")
    features = [*words, *(f"{left}\u241f{right}" for left, right in zip(words, words[1:]))]
    vector = [0.0] * DIMENSIONS
    for feature in features:
        digest = hashlib.sha256(feature.encode("utf-8")).digest()
        index = int.from_bytes(digest[:8], "big") % DIMENSIONS
        vector[index] += 1.0 if digest[8] & 1 else -1.0
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        digest = hashlib.sha256(features[0].encode("utf-8")).digest()
        vector[int.from_bytes(digest[:8], "big") % DIMENSIONS] = 1.0
        norm = 1.0
    return tuple(value / norm for value in vector)
