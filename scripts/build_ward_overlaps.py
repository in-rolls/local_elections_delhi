"""Measure land-area overlap between successive MCD electoral ward maps."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from pyproj import Transformer
from shapely import STRtree, make_valid
from shapely.geometry import shape
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT / "data/raw/ward_maps"
RELEASE = ROOT / "data/release"
PROJECT = Transformer.from_crs(4326, 32643, always_xy=True).transform
FILES = {
    2012: "delhi_early.geojson",
    2017: "delhi_2017.json",
    2022: "delhi_2022.geojson",
}


def load_map(year):
    result = {}
    for feature in json.loads((MAPS / FILES[year]).read_text())["features"]:
        props = feature["properties"]
        if year == 2017:
            ward = f"{int(props['id'])}-{props['zone']}"
        else:
            ward = str(props["Ward_No"])
            if year == 2012 and (
                props["Ward_No"] is None or ward.startswith(("CANT_", "NDMC_"))
            ):
                continue
            if year == 2022 and props["local_body"] != "Municipal Corporation of Delhi":
                continue
        geometry = make_valid(transform(PROJECT, shape(feature["geometry"])))
        if ward in result or geometry.area <= 0:
            raise ValueError(f"Duplicate or empty ward: {year} {ward}")
        result[ward] = geometry
    roster = pd.read_parquet(RELEASE / str(year) / "winners.parquet", columns=["ward"])
    if set(result) != set(roster.ward.astype(str)):
        raise ValueError(f"Map identifiers differ from election records in {year}")
    return result


def overlaps(prior_year, year, prior, later):
    keys = list(prior)
    tree = STRtree(list(prior.values()))
    rows = []
    for ward, geometry in later.items():
        for index in tree.query(geometry, predicate="intersects"):
            predecessor = keys[index]
            area = geometry.intersection(prior[predecessor]).area
            if area > 0:
                rows.append(
                    (
                        prior_year,
                        year,
                        predecessor,
                        ward,
                        area,
                        area / geometry.area,
                        area / prior[predecessor].area,
                    )
                )
    frame = pd.DataFrame(
        rows,
        columns=[
            "prior_year",
            "year",
            "prior_ward",
            "ward",
            "overlap_m2",
            "share_of_later",
            "share_of_prior",
        ],
    )
    if set(frame.ward) != set(later) or set(frame.prior_ward) != set(prior):
        raise ValueError("At least one ward has no positive-area intersection")
    return frame.sort_values(["ward", "overlap_m2"], ascending=[True, False])


if __name__ == "__main__":
    maps = {year: load_map(year) for year in FILES}
    result = pd.concat(
        [overlaps(a, b, maps[a], maps[b]) for a, b in [(2012, 2017), (2017, 2022)]]
    )
    result.to_csv(
        RELEASE / "persistence/ward_area_overlaps.csv",
        index=False,
        float_format="%.10g",
    )
