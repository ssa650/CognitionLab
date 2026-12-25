"""Offline integrity checks for the aggregate reference, independent of the adapter."""

import csv
import hashlib
from decimal import Decimal
from importlib.resources import files


def test_published_table_d1() -> None:
    data = files("cognitionlab").joinpath("data", "pachur_d1.csv").read_bytes()
    assert hashlib.sha256(data).hexdigest() == (
        "cdc39ab029d820e8a3f88051c298d40fd07d52a598dcf6a730a3359b21f1b21e"
    )
    rows = list(csv.DictReader(data.decode("ascii").splitlines()))
    assert [int(row["row"]) for row in rows] == list(range(1, 25))
    for row in rows:
        percentage = Decimal(row["pct_a"])
        assert 0 <= percentage <= 100 and percentage % Decimal("2.5") == 0
        for option in ("a", "b"):
            first, second = (Decimal(row[f"p_{option}{i}"]) for i in (1, 2))
            assert first > 0 and second > 0 and first + second == 1
