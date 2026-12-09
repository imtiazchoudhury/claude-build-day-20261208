#!/usr/bin/env python3
"""Proof for the safeguard: plant typos in otherwise-correct I-129 values and confirm every one is flagged.

Runs fully on this computer (Model A + deterministic rules). Model B (Claude) is NOT counted here,
so a pass means the safeguard works even with no cloud model. Also checks:
  * baseline: the five demo passports produce values that equal ground_truth.csv
  * export block: signing off / exporting with open flags is refused
  * PDF: values written into the I-129 read back exactly

Usage:  python3 tests/seeded_typos.py
"""
import copy
import csv
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from i129app import checks, config, extract, intake, mapping, pipeline, fill  # noqa: E402

SET = config.PASSPORT_DIR / "synthetic_passports_test_set"
DEMO = ["passport_01_clean.jpg", "passport_02_rotated.jpg", "passport_03_blurred.jpg",
        "passport_04_noisy.jpg", "passport_05_lowlight.jpg"]
NOT_RUN = "Independent AI check not run"


def gt_values(row, ben):
    d = lambda s: datetime.strptime(s, "%d %b %Y").strftime("%m/%d/%Y")
    v = {"family_name": row["surname"], "given_name": row["given_names"], "middle_name": None,
         "dob": d(row["dob"]), "sex": row["sex"], "country_birth": row["pob"].rsplit(",", 1)[1].strip(),
         "province_birth": None, "citizenship": mapping.COUNTRY_BY_DEMONYM[row["nationality"]],
         "passport_no": row["passport_no"], "passport_issued": d(row["issue"]), "passport_expires": d(row["expiry"]),
         "country_issuance": mapping.COUNTRY_BY_CODE[row["country"]]}
    if not ben.get("in_us"):
        for k in mapping.ITEM6:
            v[k] = None
    return v


# (passport, field, wrong value, what kind of human error it imitates)
TYPOS = [
    ("passport_03_blurred.jpg", "passport_no", "N43575717", "transposed digits in passport number"),
    ("passport_01_clean.jpg", "family_name", "GARCIA LOPZ", "dropped letter in surname"),
    ("passport_02_rotated.jpg", "dob", "11/07/1976", "day and month swapped"),
    ("passport_01_clean.jpg", "sex", "F", "wrong sex box"),
    ("passport_05_lowlight.jpg", "passport_expires", "10/17/2023", "wrong expiry year"),
    ("passport_05_lowlight.jpg", "passport_issued", "10/19/2023", "issue date off by one day"),
    ("passport_04_noisy.jpg", "given_name", "ANA MARIA", "misspelled given name"),
    ("passport_02_rotated.jpg", "citizenship", "UTOPIAN", "nationality word instead of country name"),
    ("passport_03_blurred.jpg", "province_birth", "STONE CREEK", "city typed into Province of Birth"),
    ("passport_05_lowlight.jpg", "passport_no", "D67IO2035", "letters I/O typed for digits 1/0"),
    ("passport_04_noisy.jpg", "passport_no", "E96542925", "Item 6 filled for a beneficiary abroad"),
]


def real_flags(fl):
    return [x for x in fl if not x.startswith(NOT_RUN)]


def main():
    rows = {r["file"]: r for r in csv.DictReader(open(SET / "ground_truth.csv"))}
    data = intake.load()
    exts, bens, ok = {}, {}, True
    print("== Baseline: Model A reading vs. ground truth (five demo passports)")
    for f in DEMO:
        ben = intake.beneficiary(data, f"synthetic_passports_test_set/{f}")
        ext = extract.extract(SET / f)
        exts[f], bens[f] = ext, ben
        want = gt_values(rows[f], ben)
        got = mapping.build_values(ext["viz"], ben)
        diff = {k: (got[k], want[k]) for k in want if got[k] != want[k]}
        mrz_ok = bool(ext["mrz"] and ext["mrz"]["valid"])
        print(f"  {f:26s} MRZ valid={mrz_ok}  fields correct {len(want) - len(diff)}/{len(want)}  {diff if diff else ''}")
        clean = checks.check_form(want, ext, ben, None)
        extra = {k: real_flags(v) for k, v in clean.items() if real_flags(v)}
        print(f"  {'':26s} flags on the CORRECT values (expected: multi-word given name only): {extra or 'none'}")

    print("\n== Seeded typos (Model B not counted)")
    caught = 0
    for f, field, wrong, why in TYPOS:
        vals = gt_values(rows[f], bens[f])
        vals[field] = wrong
        fl = real_flags(checks.check_form(vals, exts[f], bens[f], None)[field])
        hit = bool(fl)
        caught += hit
        print(f"  [{'CAUGHT' if hit else 'MISSED'}] {f[:11]} {field:17s} {why:45s} -> {fl[0] if fl else '-'}")
    print(f"\n  RESULT: {caught}/{len(TYPOS)} planted typos flagged")
    ok &= caught == len(TYPOS)

    print("\n== Export block (10 attempts with open flags or no sign-off)")
    tmp = config.BASE_DIR / "work"
    rec = pipeline.process(SET / DEMO[0], use_model_b=False)
    blocked = 0
    for i in range(10):
        try:
            (pipeline.signoff if i % 2 else pipeline.export)(rec["id"], *(["Test Attorney"] if i % 2 else []))
        except PermissionError:
            blocked += 1
    print(f"  RESULT: {blocked}/10 attempts blocked")
    ok &= blocked == 10

    print("\n== PDF fill and read-back (all five, ground-truth values)")
    pdf_ok = 0
    for f in DEMO:
        want = gt_values(rows[f], bens[f])
        out = fill.fill(want, data["petition"], bens[f], tmp / "test_output" / f"I-129_{f[:11]}.pdf")
        back = fill.read_back(out)
        good = all(back.get(mapping.FIELDS[k][3]) == v for k, v in want.items() if v and k != "sex")
        good &= ("Line1_Gender_P3[0]" if want["sex"] == "M" else "Line1_Gender_P3[1]") in \
            [t for t, val in back.items() if val.startswith("/") and val != "/Off"]
        pdf_ok += good
        print(f"  {f:26s} {'OK' if good else 'MISMATCH'}  -> {out.name}")
    print(f"  RESULT: {pdf_ok}/5 filled PDFs read back exactly")
    ok &= pdf_ok == 5
    print("\nOVERALL:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
