"""Extract all 2012 ward result rows from the archived publication mirror."""

import hashlib
import re
from pathlib import Path

import pandas as pd
from parse_sources import pdf_text

SOURCE = "data/raw/2012/results_mirror.pdf"
SHA256 = "0ec108fb21cf159e99aedc9b5a366fc72aaadf633b05c81defb09165190b6c08"


def parse_results(root):
    source = root / SOURCE
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA256:
        raise ValueError("2012 result mirror changed")
    rows = []
    totals = {}
    ward = None
    for page, text in enumerate(pdf_text(source).split("\f"), 1):
        for line in text.splitlines():
            header = re.match(r"Ward No & Name\s+(\d+)\s*-", line)
            if header:
                ward = int(header[1])
            record = re.fullmatch(r"\s*(\d+) +(.+?)\s{2,}(.+?)\s{2,}(\d+)\s*", line)
            if record:
                rows.append(
                    [ward, int(record[1]), record[2], record[3], int(record[4]), page]
                )
            elif line.strip() == "PARTY":
                rows[-1][3] += " PARTY"
            total = re.search(r"Total Votes Polled\s+(\d+)", line)
            if total:
                if ward in totals:
                    raise ValueError(f"Duplicate ward total {ward}")
                totals[ward] = int(total[1])
    frame = pd.DataFrame(
        rows, columns=["ward", "rank", "name", "party", "votes", "page"]
    )
    if (
        len(frame) != 2423
        or set(totals) != set(range(1, 273))
        or frame.groupby("ward").votes.sum().to_dict() != totals
        or not frame["rank"].eq(frame.groupby("ward").cumcount() + 1).all()
    ):
        raise ValueError("Incomplete 2012 results or invalid ranks or vote totals")
    return frame


# Only merged, shifted, or duplicated names confirmed by both the candidate
# list and result sheet. The original spelling stays in the source workbook.
NAME_REVIEW = {
    2619: "ROHTASH SINGH",
    3274: "MOHD. IRFAN QURESHI 5 NOOR SHAMS",
    3275: "ZAHEER AHMED",
    3276: "SIKANDAR JAMAL",
    3277: "GURDEEP SINGH CHAWLA",
    3278: None,
    3621: "PUSHPA GUPTA",
    4146: "MUNNA KHAN",
    4766: "USHA UPADHYAY",
    4767: "SATYA WATI",
}


def reconcile_names(candidates, results):
    affected = candidates.goyal_excel_row.isin(NAME_REVIEW)
    review = candidates.loc[affected].copy()
    raw = review.set_index("goyal_excel_row").candidate_name
    if (
        len(review) != len(NAME_REVIEW)
        or raw.where(raw.notna(), None).to_dict() != NAME_REVIEW
    ):
        raise ValueError("Unexpected 2012 source names")
    lookup = results.set_index(["ward", "rank", "votes"]).name
    names = lookup.reindex(pd.MultiIndex.from_frame(review[["ward", "rank", "votes"]]))
    if names.isna().any() or review.is_winner.any():
        raise ValueError("Unexpected rank or votes in 2012 name review")
    candidates.loc[affected, "candidate_name"] = names.to_numpy()
    # The linked profile named a different person. Retain the raw education.
    reject = candidates.goyal_excel_row.isin([2619, 4766, 4767])
    candidates.loc[reject, "education"] = None
    candidates.loc[reject, "graduate"] = pd.NA
    candidates.loc[reject, "education_source"] = "unresolved_name"


def reconcile_ranks(candidates, results):
    # Ward 101 skips rank 4. Match on candidate and votes without using rank.
    mask = candidates.goyal_excel_row.isin([3430, 3431])
    source = candidates.loc[mask].sort_values("goyal_excel_row")
    if source[["ward", "rank"]].values.tolist() != [[101, 5], [101, 6]]:
        raise ValueError("Unexpected ranks in ward 101")
    lookup = results.loc[results.ward.eq(101)].set_index(["name", "votes"])
    ranks = lookup["rank"].reindex(
        pd.MultiIndex.from_frame(source[["candidate_name", "votes"]])
    )
    if ranks.tolist() != [4, 5]:
        raise ValueError("Ward 101 result does not match the two candidates")
    candidates.loc[source.index, "rank"] = ranks.to_numpy()


def reconcile_votes(candidates, results):
    # Both candidates named Munni must be matched by party and rank.
    source = candidates.sort_values("goyal_excel_row")
    source = source[source.goyal_excel_row.isin([4262, 4593, 4594])]
    if source[["ward", "rank", "candidate_name", "party", "votes"]].values.tolist() != [
        [202, 10, "SUNIL KUMAR", "IND", 135],
        [234, 5, "MUNNI", "LJSP", 90],
        [234, 6, "MUNNI", "IUML", 91],
    ]:
        raise ValueError("Unexpected source rows in 2012 vote review")
    check = results.set_index(["ward", "rank"]).reindex(
        pd.MultiIndex.from_frame(source[["ward", "rank"]])
    )
    if (
        check.name.tolist() != source.candidate_name.tolist()
        or check.party.tolist()
        != ["INDEPENDENT", "LOK JAN SHAKTI PARTY", "INDIAN UNION MUSLIM LEAGUE"]
    ):
        raise ValueError("2012 vote review does not match name and party")
    candidates.loc[source.index, "votes"] = check.votes.to_numpy()
    ordered = candidates.sort_values(["ward", "rank"])
    if not ordered.votes.reset_index(drop=True).equals(
        results.sort_values(["ward", "rank"]).votes.reset_index(drop=True)
    ):
        raise ValueError("2012 vote counts differ from the full results")


# Workbook rows, with their original party codes, identified by comparing
# the ranked returns with each ward's SEC nomination list.
PARTY_REVIEW = {
    3141: "IND",
    3446: "IND",
    3447: "SP",
    4084: "IND",
    4287: "RLD",
    4345: "IND",
    4540: "IND",
    4541: "BSP",
}
PARTY_CODES = {
    "SAMAJWADI PARTY": "SP",
    "INDEPENDENT": "IND",
    "JAMMU & KASHMIR NATIONAL CONFERENCE": "JKNC",
    "RASHTRIYA JANATA DAL": "RJD",
    "JANATA DAL (UNITED)": "JD(U)",
    "BAHUJAN SAMAJ PARTY": "BSP",
}


def reconcile_nonwinner_parties(candidates, results):
    mask = candidates.goyal_excel_row.isin(PARTY_REVIEW)
    source = candidates.loc[mask]
    if (
        len(source) != len(PARTY_REVIEW)
        or source.set_index("goyal_excel_row").party.to_dict() != PARTY_REVIEW
        or source.is_winner.any()
    ):
        raise ValueError("Unexpected nonwinner party source")
    key = pd.MultiIndex.from_frame(source[["ward", "rank", "votes"]])
    matches = results.set_index(["ward", "rank", "votes"]).reindex(key)
    codes = matches.party.map(PARTY_CODES)
    if (
        matches.name.tolist() != source.candidate_name.str.strip().tolist()
        or codes.isna().any()
        or (codes.to_numpy() == source.party.to_numpy()).any()
    ):
        raise ValueError("Unconfirmed 2012 nonwinner party change")
    candidates.loc[mask, "party"] = codes.to_numpy()


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    parse_results(root).to_csv(
        root / "data/extracted/2012/results_mirror.csv", index=False
    )
