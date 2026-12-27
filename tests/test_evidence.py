"""Algebraic fixtures only. No model, credentials or network."""

import json
import sys

import numpy as np
import pytest

from cognitionlab.__main__ import main
from cognitionlab.evidence import (
    EvidenceStudy,
    Quartet,
    Readout,
    exchange_attention,
    parse_evidence,
)


def sample(family, name, change=1.0):
    a = Readout(first=change, second=0.0, target=5.0, competitor=3.0)
    b = Readout(first=0.0, second=0.0, target=3.0, competitor=3.0)
    c = Readout(first=0.0, second=0.0, target=2.0, competitor=3.0)
    return Quartet(
        family=family, case=name, probes=(0, 1), targets=(2, 2), original=(a, b), edited=(c, a)
    )


def dataset():
    cases = (sample("x", "1"), sample("x", "2"), sample("y", "1", -1.0), sample("z", "3", 0.0))
    return EvidenceStudy(study="fixture", model="toy", scale="logit", cases=cases)


def test_ties_clustering_and_cli(tmp_path, capsys, monkeypatch):
    s = dataset()
    metrics = s.cases[0].measures()
    assert metrics == {
        "positive_credit": 1.0,
        "interaction": 2.0,
        "unique_target_rate": 0.5,
        "target_tie_rate": 0.25,
        "mean_target_margin": 0.75,
    }
    r = s.report()
    assert (r["cases"], r["families"]) == (4, 3)
    assert r["means"]["positive_credit"] == 0.5
    assert r["means"]["interaction"] == 0.0
    assert r["credit_signs"] == {
        "above_half": 1,
        "below_half": 1,
        "tied": 1,
        "two_sided_p": 1.0,
        "two_sided_log10_p": 0.0,
        "p_underflow": False,
        "fraction_above_if_informative": 0.5,
        "exact_interval_95": pytest.approx([1 - 0.975**0.5, 0.975**0.5]),
    }
    p = tmp_path / "obs.json"
    p.write_text(s.model_dump_json())
    monkeypatch.setattr(sys, "argv", ["cognitionlab", "evidence", str(p)])
    main()
    assert json.loads(capsys.readouterr().out) == r
    p.write_text('{"model":"private-example","model":"toy"}')
    with pytest.raises(SystemExit) as err:
        main()
    assert err.value.code == 2
    assert "private-example" not in capsys.readouterr().err


def test_additive_counterexample_and_shift():
    def grid(offset):
        rows = []
        for layout in (12.0, 15.0):
            for question in (1.0, -1.0):
                z = np.array([layout + question, 0.0, -3.0, 22.0])
                if offset:
                    z -= np.logaddexp.reduce(z)
                rows.append(Readout.from_scores(z, (0, 1), 2))
        return Quartet(
            family="a",
            case="x",
            probes=(0, 1),
            targets=(2, 2),
            original=tuple(rows[:2]),
            edited=tuple(rows[2:]),
        )

    assert grid(False).interaction == 0.0
    assert grid(True).interaction == pytest.approx(0.0, abs=1e-12)
    assert grid(True).measures()["unique_target_rate"] == 0.0
    s = EvidenceStudy(study="fixture", scale="logit", model="toy", cases=(grid(False),))
    assert s.report()["credit_signs"]["tied"] == 1
    assert s.report()["credit_signs"]["two_sided_p"] == 1.0


def test_input_integrity():
    data = dataset().model_dump(mode="json")
    for k, v in [("probes", [0, 0]), ("targets", [0, 2]), ("probes", [False, 1]), ("case", "")]:
        modified = json.loads(json.dumps(data))
        modified["cases"][0][k] = v
        with pytest.raises(ValueError):
            parse_evidence(json.dumps(modified).encode())
    with pytest.raises(ValueError):
        parse_evidence(b'{"x":2,"\\u0078":1}')
    data["cases"].append(data["cases"][0])
    with pytest.raises(ValueError):
        parse_evidence(json.dumps(data).encode())
    with pytest.raises(ValueError):
        parse_evidence(b" " * (16 * 1024 * 1024 + 1))
    with pytest.raises(ValueError):
        Readout(first=2.0, second=1.0, target=3.0, competitor=1.0)
    for probes, correct in [
        ((0, 1), 1),
        ((1, 1), 2),
        ((0, -1), 2),
        ((1, 2), 3),
        ((0, False), 2),
    ]:
        with pytest.raises(ValueError):
            Readout.from_scores(np.ones(3), probes, correct)
    for scores in (np.ones((2, 3)), np.array([2.0, 1.0, np.nan]), np.array([2.0, 1.0, np.inf])):
        with pytest.raises(ValueError):
            Readout.from_scores(scores, (0, 1), 2)


def test_attention_invariants():
    rng = np.random.default_rng(54)
    for _ in range(80):
        a, b = rng.dirichlet(np.ones(11), size=2)
        keep = a.copy()
        idx = (0, 3, 5)
        subset = np.isin(np.arange(11), idx)
        for op in ("both", "conditional", "mass"):
            y = exchange_attention(a, b, idx, op)
            assert not np.shares_memory(y, a) and not np.shares_memory(y, b)
            assert np.isclose(y.sum(), 1.0) and (y >= 0.0).all()
            assert np.isclose(y[subset].sum(), (a if op == "conditional" else b)[subset].sum())
            source = a if op == "mass" else b
            np.testing.assert_allclose(y[subset] / y[0], source[subset] / source[0])
            np.testing.assert_allclose(y[~subset] / y[1], a[~subset] / a[1])
            np.testing.assert_array_equal(a, keep)
            if op == "conditional":
                np.testing.assert_array_equal(y[~subset], a[~subset])
        comp = exchange_attention(exchange_attention(a, b, idx, "mass"), b, idx, "conditional")
        np.testing.assert_allclose(comp, exchange_attention(a, b, idx, "both"))


def test_saturation_and_invalid():
    a = np.array([1.0, 0.0, 0.0])
    b = np.array([0.3, 0.3, 0.4])
    for op in ("mass", "both"):
        with pytest.raises(ValueError):
            exchange_attention(a, b, (0, 1), op)
    np.testing.assert_array_equal(
        exchange_attention(a, b, (0, 1), "conditional"), [0.5, 0.5, 0.0]
    )
    np.testing.assert_array_equal(exchange_attention(a, a, (1, 2), "conditional"), a)
    for row in (a[:-1], np.ones(3), np.array([1.0, -0.01, 0.01]), np.array([0.0, 0.0, np.nan])):
        with pytest.raises(ValueError):
            exchange_attention(b, row, (0,), "conditional")
    for sites in ((), (0, 1, 2), (1, 1), (1, False), (0, 3)):
        with pytest.raises(ValueError):
            exchange_attention(a, b, sites, "both")
    tiny = np.array([0.5, 0.5, 1e-25], np.float32)
    # A new positive mass cannot be assigned without a defined recipient conditional.
    with pytest.raises(ValueError, match="zero weight"):
        exchange_attention(a, tiny, (1,), "mass")
    assert exchange_attention(tiny, b, (2,), "mass")[0] > 0
    assert exchange_attention(b, tiny, (0, 1), "mass")[2] > 0


def test_exact_family_sign_and_precision():
    cases = tuple(sample(str(i), "a") for i in range(6)) + (sample("t", "a", 0.0),)
    result = EvidenceStudy(study="fixture", scale="logit", model="toy", cases=cases).report()
    sign = result["credit_signs"]
    assert sign["tied"] == 1
    assert sign["two_sided_p"] == 2 / 64
    assert sign["fraction_above_if_informative"] == 1.0
    assert sign["exact_interval_95"] == pytest.approx([0.025 ** (1 / 6), 1.0])
    tied = EvidenceStudy(study="fixture", scale="logit", model="toy", cases=cases[-1:]).report()
    assert tied["credit_signs"]["exact_interval_95"] is None
    for bad in (True, "1", float("inf"), float("nan")):
        with pytest.raises(ValueError):
            Readout(first=bad, second=0.0, target=1.0, competitor=3.0)
    with pytest.raises(ValueError):
        exchange_attention(np.ones(4) * 0.25, np.ones(4) * 0.25, (0,), "wrong")
    bad_utf8 = b'{"model":"\xff"}'
    with pytest.raises(ValueError):
        parse_evidence(bad_utf8)


def test_mass_swap_no_information_loss_on_complement():
    # Avoid rounding a small positive complement to zero by subtracting from one.
    a, b = np.array([0.1, 0.1, 0.2, 0.6]), np.array([1.0, 0.0, 1e-280, 1e-280])
    c = exchange_attention(a, b, (0, 1), "both")
    assert c.tolist()[:2] == [1.0, 0.0]
    assert c[2] > 0 and c[3] / c[2] == pytest.approx(3.0)
    assert exchange_attention(a, b, (0, 1), "mass")[0] == 0.5
    with pytest.raises(ValueError):
        exchange_attention(a, b, (1,), "conditional")


def test_float32_saturation_is_closed_and_probability_scales():
    a = np.array([0.6, 0.4, 0], np.float32)
    b = np.array([1.0, 0.0, 0.0], np.float32)
    for op in ("mass", "conditional", "both"):
        for x, y in ((b, a), (a, b)):
            r = exchange_attention(x, y, (0, 1), op)
            assert r.min() >= 0 and r.max() <= 1 and r.sum() == pytest.approx(1.0, abs=2e-15)
            np.testing.assert_allclose(exchange_attention(r, r, (0, 1), op), r)
    with pytest.raises(ValueError, match="log probabilities"):
        EvidenceStudy(
            study="toy", model="fake", scale="log_probability", cases=(sample("a", "b"),)
        )
    a = Readout(first=-4.0, second=-5.0, target=-1.0, competitor=-2.0)
    case = Quartet(
        family="a", case="b", probes=(0, 1), targets=(2, 3), original=(a, a), edited=(a, a)
    )
    assert (
        EvidenceStudy(
            study="toy", model="fake", scale="log_probability", cases=(case,)
        ).report()["families"]
        == 1
    )


def test_small_probabilities_never_reported_as_zero():
    rows = tuple(sample(str(i), "a") for i in range(1500))
    s = EvidenceStudy(study="fixture", scale="logit", model="toy", cases=rows).report()[
        "credit_signs"
    ]
    assert s["p_underflow"] is True and s["two_sided_p"] is None
    assert s["two_sided_log10_p"] == pytest.approx(-1499 * np.log10(2))


def test_last_representable_sign_probability():
    rows = tuple(sample(str(i), "a") for i in range(1075))
    s = EvidenceStudy(study="fixture", scale="logit", model="toy", cases=rows).report()[
        "credit_signs"
    ]
    assert s["two_sided_p"] == float(np.nextafter(0.0, 1.0))
    assert s["p_underflow"] is False
