"""Validate the frozen V5 artifact against CGWB pre-monsoon records.

Run from backend with the pinned State database and two official PDF files.
Requires pypdf==7.4.2 in the offline environment.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata

import numpy as np
from pypdf import PdfReader
from scipy.spatial import cKDTree

from explain import extended
from phase9 import forecast
from prediction import artifact, features, visits
from state_db import STATE
from train import metrics

SOURCE = "https://cgwb.gov.in/en/ground-water-quality"
SOURCES = {
    2023: ("https://cgwb.gov.in/sites/default/files/inline-files/final_nhs-wq_pre_2023_compressed.pdf",
           "0225197703aded0b02d07fb37a8e6e146497bf499fc09cc50c55a618398c354a",
           79, 94),
    2024: ("https://cgwb.gov.in/sites/default/files/inline-files/CGWB_GWQ_2024.pdf",
           "38a7410e93148ffc84dd9f7e3a01271aa19b28a7bcfd01451c3cbd661f428b5b",
           56, 65),
}
DISTRICTS = """Ariyalur Chengalpattu Chennai Coimbatore Cuddalore Dharmapuri Dindigul Erode
Kallakurichi Kancheepuram Kanchipuram Kanyakumari Kanniyakumari Karur Krishnagiri Madurai
Mayiladuthurai Nagapattinam Namakkal Nilgiris Perambalur Pudukkottai Ramanathapuram
Ranipet Salem Sivaganga Tenkasi Thanjavur Theni Thiruvallur Tiruvallur Thiruvarur
Tiruvarur Thiruvannamalai Tiruvannamalai Tiruchirappalli Trichy Thiruchirapalli
Tirunelveli Tirupattur Tiruppur Tirupur Tuticorin Thoothukudi Vellore Villupuram
Viluppuram Virudhunagar""".split()
MATCH_METRES = 100
TRAIN_BUFFER_METRES = 100
MISSING = {"-", "NA", "ND", "BDL", "N/A"}


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", text).lower()))


def measurement(token):
    if token.upper() in MISSING or token.startswith(("<", ">")):
        return None
    value = float(token)
    if not math.isfinite(value) or value < 0:
        return None
    return value


def coordinates(text, year):
    suffix = r"\s+2023\s+" if year == 2023 else r"\s+"
    return re.search(r"\s+([78]\d\.\d+|[78]\d)\s+(\d{1,2}\.\d+|\d{1,2})" + suffix, text)


def extract(year, file):
    url, checksum, first, last = SOURCES[year]
    if hashlib.sha256(file.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"{year} source checksum differs. Reaudit the PDF schema and version.")
    reader = PdfReader(file)
    rows, audit = [], Counter()
    prefix = r"^\s*(\d+)\s+" + (r"2024\s+Pre.Monsoon\s+" if year == 2024 else "") + r"Tamil\s+Nadu\s+"
    for page_no in range(first, last + 1):
        for line in reader.pages[page_no - 1].extract_text().splitlines():
            start = re.match(prefix, line)
            if not start:
                continue
            audit["tamil_nadu_rows"] += 1
            content = line[start.end():]
            point = coordinates(content, year)
            if not point:
                audit["unparsed"] += 1
                continue
            longitude, latitude = map(float, point.groups())
            if not (76 <= longitude <= 81 and 8 <= latitude <= 14):
                audit["outside_coordinates"] += 1
                continue
            district, _, name = content[:point.start()].partition(" ")
            if normalize(district) not in {d.lower() for d in DISTRICTS} or not normalize(name):
                audit["unparsed_district_or_name"] += 1
                continue
            values = content[point.end():].split()
            try:
                if year == 2023 and len(values) == 17:
                    ph, ec, chloride, fluoride, nitrate = (measurement(values[i]) for i in (0, 1, 4, 5, 7))
                    tds = None  # This edition does not list TDS.
                elif year == 2024 and len(values) == 27:
                    ph, ec, tds, chloride, nitrate, fluoride = (
                        measurement(values[i]) for i in (0, 1, 2, 6, 7, 11)
                    )
                else:
                    audit[f"unexpected_columns_{len(values)}"] += 1
                    continue
            except ValueError:
                audit["unparsed_value"] += 1
                continue
            if nitrate is None or nitrate == 0:
                audit["missing_censored_or_zero_nitrate"] += 1
                continue
            if ph is not None and not 0 <= ph <= 14:
                audit["invalid_ph"] += 1
                ph = None
            rows.append(dict(
                station=f"CGWB-{year}-{start[1]}", district=normalize(district),
                name=normalize(name), latitude=latitude, longitude=longitude,
                date=f"{year}-05-01", NO3=nitrate, EC=ec, pH=ph, TDS=tds,
                chloride=chloride, fluoride=fluoride,
            ))
    if not rows:
        raise ValueError(f"No {year} rows extracted")
    if len({r['station'] for r in rows}) != len(rows):
        raise ValueError(f"Repeated serial in {year}")
    audit["usable"] = len(rows)
    return rows, dict(audit)


def point(row):
    lat, lon = (math.radians(row[k]) for k in ("latitude", "longitude"))
    radius = 6371000
    return (radius * math.cos(lat) * math.cos(lon),
            radius * math.cos(lat) * math.sin(lon), radius * math.sin(lat))


def pair(origins, outcomes, training):
    audit = Counter()
    tree = cKDTree([point(row) for row in outcomes])
    prior = cKDTree([point(row) for row in origins])
    source = cKDTree([point(row) for row in training])
    matches = []
    for i, origin in enumerate(origins):
        close = tree.query_ball_point(point(origin), r=MATCH_METRES)
        if len(close) != 1:
            audit["no_unique_target_nearby"] += 1
            continue
        target = outcomes[close[0]]
        if prior.query_ball_point(point(target), r=MATCH_METRES) != [i]:
            audit["ambiguous_origin"] += 1
            continue
        if origin["district"] != target["district"] or not (
            " " + target["name"]
        ).endswith(" " + origin["name"]):
            audit["location_label_mismatch"] += 1
            continue
        if min(source.query(point(origin))[0], source.query(point(target))[0]) <= TRAIN_BUFFER_METRES:
            audit["near_state_training_location"] += 1
            continue
        audit["matched"] += 1
        matches.append((origin, target))
    return matches, dict(audit)


def ece(observed, probabilities):
    bins = np.minimum((probabilities * 10).astype(int), 9)
    return sum(
        ((bins == i).sum() / len(bins)) * abs(observed[bins == i].mean() - probabilities[bins == i].mean())
        for i in range(10) if (bins == i).any()
    )


def interval(y, probabilities, baseline, cutoff):
    rng = np.random.default_rng(42)
    f1b, delta = [], []
    n = len(y)
    def f1(truth, flags):
        denominator = truth.sum() + flags.sum()
        return 2 * (truth & flags).sum() / denominator if denominator else 0.0
    for _ in range(2000):
        sample = rng.integers(0, n, n)
        actual, p, old = y[sample], probabilities[sample], baseline[sample]
        f1b.append(f1(actual, p >= cutoff))
        delta.append(f1b[-1] - f1(actual, old))
    return [np.quantile(values, [.025, .975]).tolist() for values in (f1b, delta)]


def run(path23, path24):
    if not STATE.is_file():
        raise FileNotFoundError("Build the pinned 2020–23 State database first.")
    origins, audit23 = extract(2023, path23)
    outcomes, audit24 = extract(2024, path24)
    train = visits()
    matches, pairing = pair(origins, outcomes, train)
    audit = dict(extraction={"2023": audit23, "2024": audit24}, pairing=pairing)
    print(json.dumps(audit), flush=True)
    if len(matches) < 50:
        raise ValueError("Too few defensible matched locations to report this evaluation")
    model = artifact("v5")
    actual = np.array([target["NO3"] > 45 for _, target in matches])
    probabilities = np.array([forecast(model, extended(features([row]), [row])) for row, _ in matches])
    persistence = np.array([row["NO3"] > 45 for row, _ in matches])
    if actual.min() == actual.max():
        raise ValueError("Both observed classes are required")
    f1_ci, delta_ci = interval(actual, probabilities, persistence, model["cutoff"])
    result = dict(
        source="Central Ground Water Board (CGWB)", source_url=SOURCE,
        version=model["version"],
        artifact_sha256=hashlib.sha256(Path(__file__).with_name("nitrate-v5.json").read_bytes()).hexdigest(),
        datasets={str(year): {"url": spec[0], "sha256": spec[1],
                             "pages": [spec[2], spec[3]]} for year, spec in SOURCES.items()},
        origin="May 2023", outcome="May 2024", n=len(matches), positives=int(actual.sum()),
        districts=len({row["district"] for row, _ in matches}), cutoff=model["cutoff"],
        model=dict(metrics(actual, probabilities, model["cutoff"]), ece=float(ece(actual, probabilities)),
                   f1_ci=f1_ci, mean_probability=float(probabilities.mean())),
        previous_status=metrics(actual, persistence.astype(float), 0.5),
        paired_f1_delta_ci=delta_ci, audit=audit,
        match_metres=MATCH_METRES, training_buffer_metres=TRAIN_BUFFER_METRES,
    )
    print(json.dumps(result, indent=2, allow_nan=False))
    Path(__file__).with_name("external-v5.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cgwb_2023", type=Path)
    parser.add_argument("cgwb_2024", type=Path)
    args = parser.parse_args()
    run(args.cgwb_2023, args.cgwb_2024)
