"""Deterministic checks (no AI). Compares every form value against each independent reading
and returns flags. A value is never 'fixed' here; disagreements go to a person."""
import re
from datetime import date, datetime

from . import mapping
from .mapping import FIELDS, ITEM6, fmt_date

LOW_AGREEMENT = 60.0


def _norm(s):
    return re.sub(r"[^A-Z0-9]+", " ", (s or "").upper()).strip()


def _d(s):
    try:
        return datetime.strptime(s, "%m/%d/%Y").date()
    except (TypeError, ValueError):
        return None


def independent_readings(ext):
    """What each source says each form field should be (None = source has no opinion)."""
    viz, m = ext["viz"], ext.get("mrz") or {}
    mv = bool(m.get("valid"))
    given = viz.get("given_names")
    r = {k: {} for k in FIELDS}
    r["family_name"] = {"printed": viz.get("surname"), "mrz": m.get("surname") if mv else None}
    r["given_name"] = {"printed": given, "mrz": m.get("given_names") if mv else None}
    r["dob"] = {"printed": fmt_date(viz.get("dob_date")), "mrz": fmt_date(m.get("dob")) if mv else None}
    r["sex"] = {"printed": viz.get("sex"), "mrz": m.get("sex") if mv else None}
    r["citizenship"] = {"printed": mapping.COUNTRY_BY_DEMONYM.get(viz.get("nationality") or ""),
                        "mrz": mapping.COUNTRY_BY_CODE.get(m.get("nationality") or "") if mv else None}
    r["passport_no"] = {"printed": viz.get("passport_no"), "mrz": m.get("passport_no") if mv else None}
    r["passport_expires"] = {"printed": fmt_date(viz.get("expiry_date")), "mrz": fmt_date(m.get("expiry")) if mv else None}
    r["passport_issued"] = {"printed": fmt_date(viz.get("issue_date"))}
    r["country_birth"] = {"printed": mapping.country_of_birth(viz.get("pob"))}
    r["country_issuance"] = {"printed": mapping.COUNTRY_BY_CODE.get(viz.get("country_code") or ""),
                             "mrz": mapping.COUNTRY_BY_CODE.get(m.get("issuing_state") or "") if mv else None}
    r["_pob_city"] = (viz.get("pob") or "").split(",")[0].strip() or None
    r["_mrz_truncated"] = bool(m.get("name_truncated"))
    return r


def check_form(values, ext, intake, model_b=None, today=None):
    """Return {field_id: [flag, ...]} for every field. Empty list = no flag."""
    today = today or date.today()
    reads = independent_readings(ext)
    conf = ext.get("conf", {})
    m = ext.get("mrz") or {}
    in_us = bool(intake.get("in_us"))
    flags = {k: [] for k in FIELDS}
    conf_key = {"family_name": "surname", "given_name": "given_names", "dob": "dob", "sex": "sex",
                "country_birth": "pob", "citizenship": "nationality", "passport_no": "passport_no",
                "passport_issued": "issue", "passport_expires": "expiry", "country_issuance": "country_code"}

    if not m:
        flags["passport_no"].append("MRZ could not be read: no machine check available")
    elif not m.get("valid"):
        bad = ", ".join(k for k, ok in m["checks"].items() if not ok)
        flags["passport_no"].append(f"MRZ check digits fail ({bad}): re-scan or check by eye")

    for k in FIELDS:
        v = values.get(k)
        if k in ITEM6 and not in_us:
            if v:
                flags[k].append("Beneficiary is not in the U.S.: Item 6 must be blank")
            continue
        if k == "middle_name":
            g = values.get("given_name") or ""
            printed = reads["given_name"].get("printed") or ""
            if v and _norm(f"{g} {v}") != _norm(printed):
                flags[k].append("Given + middle name do not rebuild the passport's given names exactly")
            continue
        if k == "province_birth":
            if v and reads["_pob_city"] and _norm(v) == _norm(reads["_pob_city"]):
                flags[k].append("Province equals the city of birth on the passport: confirm with client")
            continue
        if not v:
            flags[k].append("Empty: could not be read with confidence")
            continue
        cmp_v = f"{v} {values['middle_name']}" if k == "given_name" and values.get("middle_name") else v
        for src, rv in reads[k].items():
            if rv is None:
                continue
            if k in ("family_name", "given_name") and src == "mrz" and reads["_mrz_truncated"]:
                same = _norm(cmp_v).startswith(_norm(rv))
            else:
                same = _norm(cmp_v) == _norm(rv)
            if not same:
                flags[k].append(f"Does not match the passport's {'MRZ' if src == 'mrz' else 'printed page'} ({rv})")
        if all(rv is None for rv in reads[k].values()):
            flags[k].append("No independent reading available")
        ck = conf_key.get(k)
        if ck and conf.get(ck) is not None and conf[ck] < LOW_AGREEMENT:
            flags[k].append(f"Low OCR agreement ({conf[ck]:.0f}%)")

    # Field-specific rules
    if values.get("given_name") and " " in values["given_name"].strip() and not values.get("middle_name"):
        flags["given_name"].append("More than one given name: confirm the given/middle split with the client")
    if values.get("sex") and values["sex"] not in ("M", "F"):
        flags["sex"].append("Sex must be M or F on this form")
    dob, exp, iss = _d(values.get("dob")), _d(values.get("passport_expires")), _d(values.get("passport_issued"))
    if values.get("dob") and not dob:
        flags["dob"].append("Not a valid date")
    if dob and dob >= today:
        flags["dob"].append("Date of birth is not in the past")
    if in_us:
        if iss and exp and iss >= exp:
            flags["passport_issued"].append("Issue date is not before expiry date")
        if iss and iss > today:
            flags["passport_issued"].append("Issue date is in the future")
        if exp and exp < today:
            flags["passport_expires"].append("Passport has EXPIRED")
        elif exp and (exp - today).days < 183:
            flags["passport_expires"].append("Passport expires within 6 months")
    if values.get("passport_no") and not re.fullmatch(r"[A-Z0-9]{6,9}", values["passport_no"]):
        flags["passport_no"].append("Unexpected passport number format")

    # Model B (independent AI) verdicts
    for k in mapping.PASSPORT_FIELDS:
        if k in ITEM6 and not in_us:
            continue
        if model_b is None:
            flags[k].append("Independent AI check not run: verify by eye")
            continue
        verdict = (model_b.get(k) or {}).get("verdict")
        if verdict == "mismatch":
            flags[k].append(f"Independent AI check: MISMATCH (sees {model_b[k].get('seen')!r})")
        elif verdict != "match":
            flags[k].append("Independent AI check could not confirm this value")
    return flags
