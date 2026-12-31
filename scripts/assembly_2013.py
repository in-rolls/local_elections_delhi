"""Read the November 16 nomination snapshot. Keep one row per paper."""

import csv
import hashlib
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

DEST = Path("data/reference/assembly/2013/papers.csv")
SHA = "dd1b0ea016acdd7e73737a3f4c1077f19d120789f66d177be4cd9ed03bfa4662"


def records(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected source PDF checksum")
    xml = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
    pages = ET.fromstring(xml).findall(".//{*}page")
    assert len(pages) == 157
    for page_no, page in enumerate(pages, 1):
        # Text is bottom-aligned. Wrapped names begin above the local
        # serial number, while the statewide serial is vertically centered.
        words = sorted(
            (round(float(w.get("yMin")), 1), float(w.get("xMin")), w.text)
            for w in page
            if float(w.get("xMin")) < 656
        )
        numbers = [t for _, x, t in words if x < 70 and t.isdigit()]
        rows = [(y, t) for y, x, t in words if 97 < x < 112 and t.isdigit()]
        previous = 175 if page_no == 1 else 145
        for serial, (y, local) in zip(numbers, rows, strict=True):
            line = [(x, t) for h, x, t in words if previous < h <= y + 1]

            def column(left, right, line=line):
                return " ".join(t for x, t in line if left < x < right)

            yield {
                "page": page_no,
                "serial": int(serial),
                "local_serial": int(local),
                "ac": int(column(515, 531)),
                "name": column(113, 246),
                "party": column(345, 395),
                "sex": column(595, 608),
                "age": int(column(630, 655)),
            }
            previous = y + 1


def main():
    rows = list(records(Path(sys.argv[1])))
    assert [r["serial"] for r in rows] == list(range(1, 1749))
    assert {r["ac"] for r in rows} == set(range(1, 71))
    assert all(r["name"] and r["party"] for r in rows)
    counts = Counter()
    for r in rows:
        counts[r["ac"]] += 1
        # Page 21 skips local serial 3, between statewide 233 and 234.
        skipped = r["ac"] == 64 and counts[64] >= 3
        assert counts[r["ac"]] + skipped == r["local_serial"], r
    fields = ("ac", "name", "party", "sex", "age")
    groups = Counter(tuple(r[k] for k in fields) for r in rows)
    print("Fields shared by papers", sorted(Counter(groups.values()).items()))
    print("Distinct combinations", len(groups))
    for r in rows:
        r["papers_sharing_fields"] = groups[tuple(r[k] for k in fields)]
    assert rows[658]["name"] == rows[659]["name"] == "VIKRAM BADHWAR"
    assert rows[658]["papers_sharing_fields"] == 2
    with open(DEST, "w", newline="") as out:
        writer = csv.DictWriter(out, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
