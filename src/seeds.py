"""Namespaced random streams. Every split (development, calibration, validation, audit, test, stress) draws from its
own namespace, so no seed is shared between splits and each stream is reproducible from its name and index alone."""
from __future__ import annotations

import hashlib

import numpy as np


def seed_of(namespace: str, *keys) -> int:
    text = namespace + "|" + "|".join(str(k) for k in keys)
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "little")


def rng(namespace: str, *keys) -> np.random.Generator:
    return np.random.default_rng(seed_of(namespace, *keys))


def split_overlap(namespaces, n_per_split: int) -> int:
    """Number of seeds that appear in more than one namespace for the first n_per_split indices (must be 0)."""
    seen, clashes = set(), 0
    for ns in namespaces:
        for i in range(n_per_split):
            s = seed_of(ns, i)
            clashes += s in seen
            seen.add(s)
    return clashes
