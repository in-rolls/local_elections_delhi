"""Checks for the supplementary Assembly records."""

import csv
import hashlib
from collections import Counter

import pytest
from assembly_2013 import DEST, records


def test_reject_unverified_source(tmp_path):
    file = tmp_path / "source.pdf"
    file.write_bytes(b"not the archived file")
    with pytest.raises(ValueError, match="checksum"):
        list(records(file))


def test_nomination_snapshot():
    sha = "b3eae7a2f320701b3213894de8222b8900a6e3c563d50212d86e1cc8824e5231"
    assert hashlib.sha256(DEST.read_bytes()).hexdigest() == sha
    with DEST.open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert list(rows[0]) == [
        "page",
        "serial",
        "local_serial",
        "ac",
        "name",
        "party",
        "sex",
        "age",
        "papers_sharing_fields",
    ]
    assert all(all(r.values()) for r in rows)
    assert [int(r["serial"]) for r in rows] == list(range(1, 1749))
    assert len({(r["ac"], r["local_serial"]) for r in rows}) == 1748
    assert {int(r["ac"]) for r in rows} == set(range(1, 71))
    assert Counter(r["sex"] for r in rows) == {"M": 1514, "F": 233, "O": 1}
    assert {r["name"] for r in rows[658:660]} == {"VIKRAM BADHWAR"}
    assert {r["papers_sharing_fields"] for r in rows[658:660]} == {"2"}
    namesakes = Counter(
        (r["party"], r["age"])
        for r in rows
        if r["ac"] == "19" and r["name"] == "JAI PARKASH"
    )
    assert namesakes == {("BJP", "43"): 3, ("IND", "38"): 1}
