"""Item-weighted estimates, paired problem-family resampling and Holm correction."""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import fmean

import numpy as np

_Trial = tuple[str, int]
_Values = dict[_Trial, float]
_BOOTSTRAPS = 2000
_SIGN_DRAWS = 4095
_EXACT_LIMIT = 15
_STATUSES = ("ok", "invalid", "budget", "error")


@dataclass
class _Arm:
    baseline: bool
    trials: set[_Trial] = field(default_factory=set)
    status: Counter[str] = field(default_factory=Counter)
    values: dict[str, _Values] = field(default_factory=lambda: defaultdict(dict))

    def add(self, row: dict, references: dict[str, float]) -> None:
        key = (row["item"], row["trial"])
        if key in self.trials:
            raise ValueError(f"Duplicate item and trial in arm: {key}")
        if self.baseline != row["baseline"]:
            raise ValueError("Inconsistent baseline flag within arm")
        self.trials.add(key)
        status = row["status"]
        if status not in _STATUSES:
            raise ValueError(f"Unknown status: {status}")
        self.status[status] += 1

        scores = dict(row["metrics"])
        if "human_similarity" in scores or "uniform_similarity" in scores:
            raise ValueError("Human similarity is derived from repeated choices")
        if status != "ok":
            scores["accuracy"] = 0.0
            # A failed response has no canonical choice, even if a fallback was logged.
            for name in (
                "choice_a",
                "human_a",
                "first_option",
                "ev_regret",
                "ev_accuracy_nontie",
            ):
                scores.pop(name, None)
        elif "accuracy" not in scores:
            raise ValueError("Successful row is missing accuracy")

        if "choice_a" in scores:
            choice, h = scores["choice_a"], scores.get("human_a")
            if choice not in (0, 1) or h is None or not 0 <= h <= 1:
                raise ValueError("Expected a binary choice and a human frequency in [0, 1]")
            if references.setdefault(key[0], h) != h:
                raise ValueError(f"Inconsistent human reference for {key[0]}")
            # Store draws. The nonlinear transformation belongs after trial aggregation.
            scores["human_similarity"] = choice
            scores["uniform_similarity"] = 0.5
        for name, value in scores.items():
            if not math.isfinite(value):
                raise ValueError(f"Non-finite metric: {name}")
            self.values[name][key] = float(value)


def _item_means(
    metric: str, values: _Values, keys: set[_Trial], references: dict[str, float]
) -> dict[str, float]:
    draws: dict[str, list[float]] = defaultdict(list)
    for key in sorted(keys):
        draws[key[0]].append(values[key])
    means = {item: fmean(samples) for item, samples in draws.items()}
    if metric in ("human_similarity", "uniform_similarity"):
        return {i: 1 - abs(q - references[i]) for i, q in means.items()}
    return means


def _interval(totals: np.ndarray, sizes: np.ndarray, seed: int) -> list[float]:
    """Resample whole families, preserving item weights even for uneven families."""
    n = len(totals)
    rng = np.random.default_rng([seed, n, 0])
    means = np.empty(_BOOTSTRAPS)
    batch = max(1, 250_000 // n)
    for start in range(0, _BOOTSTRAPS, batch):
        stop = min(start + batch, _BOOTSTRAPS)
        sample = rng.integers(n, size=(stop - start, n))
        means[start:stop] = totals[sample].sum(axis=1) / sizes[sample].sum(axis=1)
    return np.quantile(means, [0.025, 0.975]).tolist()


def _sign_test(totals: np.ndarray, seed: int) -> float:
    """Two-sided paired sign flips, keeping the direction shared within a family."""
    n = len(totals)
    threshold = abs(totals.sum()) - 1e-12 * np.abs(totals).sum()
    if n <= _EXACT_LIMIT:
        # Absolute values are symmetric, so hold the last sign fixed.
        patterns = np.arange(1 << (n - 1))[:, None]
        signs = 1 - 2 * ((patterns >> np.arange(n)) & 1)
        return float(np.mean(np.abs((signs * totals).sum(axis=1)) >= threshold))
    rng = np.random.default_rng([seed, n, 1])
    count = 1  # Include the observed assignment.
    batch = max(1, 250_000 // n)
    for start in range(0, _SIGN_DRAWS, batch):
        signs = 1 - 2 * rng.integers(2, size=(min(batch, _SIGN_DRAWS - start), n))
        count += int(np.count_nonzero(np.abs((signs * totals).sum(axis=1)) >= threshold))
    return count / (_SIGN_DRAWS + 1)


def _estimate(
    values: dict[str, float], clusters: dict[str, str], seed: int, *, paired: bool
) -> dict:
    grouped: dict[str, list[float]] = defaultdict(list)
    for item, value in values.items():
        grouped[clusters[item]].append(value)
    totals = np.array([math.fsum(grouped[c]) for c in sorted(grouped)])
    sizes = np.array([len(grouped[c]) for c in sorted(grouped)])
    result = {
        "n_clusters": len(grouped),
        "n_items": len(values),
        "delta" if paired else "mean": fmean(values.values()),
        "ci95": _interval(totals, sizes, seed) if len(grouped) > 1 else None,
    }
    if paired:
        result["p"] = _sign_test(totals, seed) if len(grouped) > 1 else None
        result["p_holm"] = None
    return result


def _holm(comparisons: list[dict]) -> None:
    """Adjust every available arm-by-metric test in one model and regime."""
    tests = sorted((c for c in comparisons if c["p"] is not None), key=lambda c: c["p"])
    adjusted = 0.0
    for index, test in enumerate(tests):
        adjusted = max(adjusted, min(1.0, (len(tests) - index) * test["p"]))
        test["p_holm"] = adjusted


def summarize(rows: list[dict], seed: int) -> dict:
    """Summarize one experiment and split. See docs/STATISTICS.md for assumptions."""
    families: dict[tuple[str, str], dict[str, _Arm]] = defaultdict(dict)
    clusters: dict[str, str] = {}
    references: dict[str, float] = {}
    warnings: set[str] = set()
    for row in rows:
        item, cluster = row["item"], row["cluster"]
        if clusters.setdefault(item, cluster) != cluster:
            raise ValueError(f"Inconsistent cluster for item {item}")
        arms = families[(row["model"], row["regime"])]
        arm = arms.setdefault(row["arm"], _Arm(row["baseline"]))
        arm.add(row, references)
    groups: list[dict] = []
    comparisons: list[dict] = []
    if not rows:
        warnings.add("No rows to summarize.")
    for (model, regime), arms in sorted(families.items()):
        controls = [name for name, arm in arms.items() if arm.baseline]
        if len(controls) > 1:
            raise ValueError(f"Ambiguous baseline for {model} / {regime}")
        if not controls:
            warnings.add(f"No baseline for {model} / {regime}. No paired comparisons.")
        contrasts: list[dict] = []
        for name, arm in sorted(arms.items()):
            label = {"model": model, "regime": regime, "arm": name}
            items = {key[0] for key in arm.trials}
            metrics: dict[str, dict] = {}
            groups.append(
                {
                    **label,
                    "baseline": arm.baseline,
                    "n_rows": len(arm.trials),
                    "n_items": len(items),
                    "n_clusters": len({clusters[i] for i in items}),
                    "status_counts": {s: arm.status[s] for s in _STATUSES},
                    "metrics": metrics,
                }
            )
            if arm.status["ok"] < len(arm.trials):
                warnings.add(
                    "Failed attempts score zero accuracy. Check coverage for other outcomes."
                )
            baseline = arms[controls[0]] if controls and not arm.baseline else None
            if baseline and arm.trials != baseline.trials:
                warnings.add(
                    "Trial sets differ across arms. Paired effects use common trials only."
                )
            if baseline and arm.values.keys() != baseline.values.keys():
                warnings.add("Some metrics are absent in one arm and cannot be compared.")
            for metric, values in sorted(arm.values.items()):
                means = _item_means(metric, values, set(values), references)
                metrics[metric] = {
                    **_estimate(means, clusters, seed, paired=False),
                    "n_rows": len(values),
                }
                if metric == "human_similarity":
                    if len({item for item, _ in values}) < len(items):
                        warnings.add("Human similarity excludes items with no valid choices.")
                    if min(Counter(item for item, _ in values).values()) < 2:
                        warnings.add(
                            "A single choice per item provides a noisy estimate of frequency."
                        )
                if not baseline or metric in {"human_a", "uniform_similarity"}:
                    continue
                reference = baseline.values.get(metric, {})
                keys = values.keys() & reference.keys()
                if not keys:
                    warnings.add(
                        "Some outcomes have no common trials. Their contrasts are omitted."
                    )
                    continue
                if len(keys) < max(len(values), len(reference)):
                    warnings.add(
                        "Metric availability differs. Contrasts use matched observations."
                    )
                left = _item_means(metric, values, keys, references)
                right = _item_means(metric, reference, keys, references)
                delta = {i: mean - right[i] for i, mean in left.items()}
                contrasts.append(
                    {
                        **label,
                        "baseline": controls[0],
                        "metric": metric,
                        "n_pairs": len(keys),
                        **_estimate(delta, clusters, seed, paired=True),
                    }
                )
        _holm(contrasts)
        comparisons.extend(contrasts)
    estimates = [m for group in groups for m in group["metrics"].values()] + comparisons
    if any(e["n_clusters"] < 10 for e in estimates):
        warnings.add(
            "Fewer than ten clusters for some estimates. Treat inference as exploratory."
        )
    if any(e["n_clusters"] == 1 for e in estimates):
        warnings.add("A single cluster gives no interval or test.")
    return {
        "seed": seed,
        "groups": groups,
        "comparisons": comparisons,
        "warnings": sorted(warnings),
    }
