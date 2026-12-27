"""Crossed question and presentation measurements on explicitly supplied numeric outputs.

Nothing in this module calls a model or requests hidden reasoning. The readout
and attention intervention are separate so attention weights alone never
substitute for a measured downstream answer.
"""

from __future__ import annotations

from collections import defaultdict
from math import fsum, isfinite, log10
from statistics import fmean
from typing import Annotated, Literal, Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.stats import binomtest

Index = Annotated[int, Field(ge=0)]
Number = Annotated[float, Field(allow_inf_nan=False, ge=-1e100, le=1e100)]
Label = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Readout(_Strict):
    """One position, one common scale. The competing maximum covers all other vocabulary IDs."""

    first: Number
    second: Number
    target: Number
    competitor: Number

    @model_validator(mode="after")
    def possible(self) -> Self:
        if self.competitor < max(self.first, self.second):
            raise ValueError("competitor must include the two measured alternatives")
        if not all(
            isfinite(v) for v in (self.first - self.second, self.target - self.competitor)
        ):
            raise ValueError("unrepresentable score gap")
        return self

    @classmethod
    def from_scores(cls, scores: np.ndarray, probes: tuple[int, int], target: int) -> Self:
        """Reduce a full vocabulary vector to four scalars without retaining the distribution."""
        s = np.asarray(scores)
        if s.ndim != 1 or s.dtype.kind != "f" or not np.isfinite(s).all():
            raise ValueError("expected a finite floating-point vocabulary vector")
        if (
            len(probes) != 2
            or any(type(i) is not int or not 0 <= i < s.size for i in (*probes, target))
            or len({*probes, target}) != 3
        ):
            raise ValueError("two distinct non-target vocabulary IDs required")
        other = s.copy()
        other[target] = -np.inf
        return cls(
            first=float(s[probes[0]]),
            second=float(s[probes[1]]),
            target=float(s[target]),
            competitor=float(other.max()),
        )


class Quartet(_Strict):
    """Two questions in one fixed context, repeated after a matched rendering change."""

    family: Label
    case: Label
    probes: tuple[Index, Index]
    targets: tuple[Index, Index]
    original: tuple[Readout, Readout]
    edited: tuple[Readout, Readout]

    @model_validator(mode="after")
    def matched(self) -> Self:
        if len(set(self.probes)) != 2 or set(self.probes).intersection(self.targets):
            raise ValueError("both measured alternatives must be wrong on both questions")
        if not isfinite(self.interaction):
            raise ValueError("invalid contrast")
        return self

    @property
    def interaction(self) -> float:
        """Difference of score gaps across questions, original minus edited."""
        a, b, c, d = (*self.original, *self.edited)
        return fsum(
            (a.first, -a.second, -b.first, b.second, -c.first, c.second, d.first, -d.second)
        )

    def measures(self) -> dict[str, float]:
        t = self.interaction
        rows = (*self.original, *self.edited)
        return {
            "interaction": t,
            "positive_credit": 1.0 if t > 0 else 0.0 if t < 0 else 0.5,
            "unique_target_rate": fmean(r.target > r.competitor for r in rows),
            "target_tie_rate": fmean(r.target == r.competitor for r in rows),
            "mean_target_margin": fmean(r.target - r.competitor for r in rows),
        }


class EvidenceStudy(_Strict):
    """Pre-specified orientation. Equal family weights even for different replication counts."""

    study: Label
    model: Annotated[str, Field(min_length=1, max_length=256)]
    scale: Literal["logit", "log_probability"]
    cases: Annotated[tuple[Quartet, ...], Field(min_length=1, max_length=20000)]

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({(v.family, v.case) for v in self.cases}) != len(self.cases):
            raise ValueError("duplicate family and case")
        if self.scale == "log_probability" and any(
            max(row.competitor, row.target) > 0
            for case in self.cases
            for row in (*case.original, *case.edited)
        ):
            raise ValueError("log probabilities cannot be positive")
        return self

    def report(self) -> dict:
        by_family: dict[str, list[dict[str, float]]] = defaultdict(list)
        for v in self.cases:
            by_family[v.family].append(v.measures())

        def average(rows):
            return {k: fmean(r[k] for r in rows) for k in rows[0]}

        summaries = {k: average(rows) for k, rows in sorted(by_family.items())}
        values = list(summaries.values())
        positive = sum(r["positive_credit"] > 0.5 for r in values)
        negative = sum(r["positive_credit"] < 0.5 for r in values)
        n = positive + negative
        test = binomtest(positive, n) if n else None
        ci = test.proportion_ci(confidence_level=0.95, method="exact") if test else None
        sign_p = float(test.pvalue) if test else 1.0
        if sign_p < np.finfo(float).tiny:
            # Keep the exact binomial lower tail in integers until taking its logarithm.
            term = total = 1
            for i in range(1, min(positive, negative) + 1):
                term = term * (n - i + 1) // i
                total += term
            logp = log10(total) - (n - 1) * log10(2)
            sign_p = total / (1 << (n - 1))
        else:
            logp = log10(sign_p)
        return {
            "study": self.study,
            "model": self.model,
            "scale": self.scale,
            "families": len(values),
            "cases": len(self.cases),
            "means": average(values),
            "by_family": summaries,
            "credit_signs": {
                "above_half": positive,
                "below_half": negative,
                "tied": len(values) - positive - negative,
                "fraction_above_if_informative": positive / n if n else None,
                "exact_interval_95": [float(ci.low), float(ci.high)] if ci else None,
                "two_sided_p": sign_p or None,
                "two_sided_log10_p": logp,
                "p_underflow": sign_p == 0.0,
            },
        }


def exchange_attention(
    recipient: np.ndarray,
    donor: np.ndarray,
    sites: tuple[int, ...],
    operation: Literal["mass", "conditional", "both"],
) -> np.ndarray:
    """Transport a group weight or its conditional distribution between matched attention rows.

    Use normalized probabilities before dropout at the same query position, head and
    visible sources. Omit masked positions. Undefined conditionals raise ValueError.
    The result is a new float64 vector. Recompute the attention output and downstream
    layers separately to estimate the effect on behavior.
    """
    rows = []
    for x in (recipient, donor):
        p = np.asarray(x)
        if (
            p.ndim != 1
            or p.dtype.kind != "f"
            or not np.isfinite(p).all()
            or (p < 0).any()
            or (p > 1).any()
            or abs(fsum(p) - 1.0) > 1e-6
        ):
            raise ValueError("a finite normalized probability row is required")
        row = p.astype(np.float64)
        total = fsum(row)
        if abs(total - 1.0) > 8 * np.finfo(np.float64).eps:
            row /= total
        rows.append(row)
    a, b = rows
    if a.shape != b.shape or operation not in ("mass", "conditional", "both"):
        raise ValueError("incompatible rows or operation")
    if (
        not sites
        or any(type(i) is not int or not 0 <= i < len(a) for i in sites)
        or len(set(sites)) != len(sites)
        or len(sites) == len(a)
    ):
        raise ValueError(
            "a nonempty proper subset of unique visible source indices is required"
        )
    group = np.zeros(len(a), bool)
    group[list(sites)] = True
    out = a.copy()

    def rescale(source, weight):
        total = fsum(source)
        if not total:
            if weight == 0:
                return np.zeros_like(source)
            raise ValueError("cannot recover a positive-mass conditional from zero weight")
        # Protect the closed interval at saturation after rounding the group sum.
        return (source / total) * min(1.0, weight)

    if operation != "conditional":
        out[~group] = rescale(a[~group], fsum(b[~group]))
    if operation == "mass":
        out[group] = rescale(a[group], fsum(b[group]))
    elif operation == "both":
        out[group] = b[group]
    else:
        out[group] = rescale(b[group], fsum(a[group]))
    return out


def parse_evidence(payload: bytes) -> EvidenceStudy:
    """Reject repeated fields, including collisions after decoding JSON escapes."""
    import json

    if len(payload) > 16 * 1024 * 1024:
        raise ValueError("split exceeds 16 MiB")

    def unique(pairs):
        keys = dict(pairs)
        if len(keys) != len(pairs):
            raise ValueError("duplicate field")
        return keys

    json.loads(payload.decode("utf-8"), object_pairs_hook=unique)
    return EvidenceStudy.model_validate_json(payload)
