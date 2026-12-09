"""Intake questionnaire: load and validate (rules from Intake_Questionnaire_I-129.md)."""
import json
import re
from datetime import date, datetime

from . import config


def load():
    return json.loads(config.INTAKE_FILE.read_text())


def beneficiary(data, rel_path):
    return dict(data.get("beneficiaries", {}).get(rel_path, {"in_us": False}))


def _date(s):
    try:
        return datetime.strptime(s, "%m/%d/%Y").date()
    except (TypeError, ValueError):
        return None


def validate(petition, ben, passport_issued=None):
    """Return a list of (question, problem). Empty list = intake passes."""
    e = []
    p = petition
    req = lambda k, q: e.append((q, "Required")) if not str(p.get(k) or "").strip() else None
    req("company_name", "A2 Company name")
    req("street", "A5 Street")
    req("city", "A7 City")
    req("classification", "B1 Classification symbol")
    if len(p.get("street") or "") > 34:
        e.append(("A5 Street", "Over 34 characters"))
    if p.get("zip") and not re.fullmatch(r"\d{5}", p["zip"]):
        e.append(("A9 ZIP", "Must be exactly 5 digits"))
    if p.get("daytime_phone") and not re.fullmatch(r"\d{1,15}", p["daytime_phone"]):
        e.append(("A11 Daytime phone", "Digits only, up to 15"))
    if p.get("email") and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", p["email"]):
        e.append(("A13 Email", "Not a valid email"))
    if p.get("fein") and not re.fullmatch(r"\d{9}", p["fein"]):
        e.append(("A14 FEIN", "Must be 9 digits"))
    if p.get("basis") not in ("new", "continuation", "previouschange", "concurrent", "change", "amended"):
        e.append(("B2 Basis", "Pick exactly one"))
    rn = p.get("receipt_number") or ""
    if not (rn == "None" or re.fullmatch(r"[A-Z]{3}\d{10}", rn)):
        e.append(("B3 Receipt number", "13 characters (3 letters + 10 digits) or 'None'"))
    if p.get("requested_action") not in list("ABCDEF"):
        e.append(("B4 Requested action", "Pick exactly one"))
    if not re.fullmatch(r"[1-9]\d{0,6}", str(p.get("workers") or "")):
        e.append(("B5 Workers", "Whole number of 1 or more"))
    elif int(p["workers"]) > 1:
        e.append(("B5 Workers", "More than 1: Attachment-1 must be completed by hand"))

    if ben.get("in_us"):
        arr = _date(ben.get("date_of_last_arrival"))
        if not arr:
            e.append(("C9 Date of last arrival", "Required, mm/dd/yyyy"))
        elif arr > date.today():
            e.append(("C9 Date of last arrival", "In the future"))
        elif passport_issued and _date(passport_issued) and arr < _date(passport_issued):
            e.append(("C9 Date of last arrival", "Before the passport issue date"))
        if not re.fullmatch(r"[A-Z0-9]{11}", ben.get("i94_number") or ""):
            e.append(("C10 I-94 number", "Exactly 11 characters"))
        if not ben.get("current_status"):
            e.append(("C11 Current status", "Required"))
        se = ben.get("status_expires")
        if not (se == "D/S" or _date(se)):
            e.append(("C12 Status expires", "Date (mm/dd/yyyy) or D/S"))
    else:
        for k, q in (("date_of_last_arrival", "C9"), ("i94_number", "C10"), ("current_status", "C11"), ("status_expires", "C12")):
            if ben.get(k):
                e.append((q, "Must be blank when the beneficiary is not in the U.S."))
    pb = ben.get("province_of_birth")
    if pb and len(pb) > 20:
        e.append(("C5 Province of birth", "Over 20 characters"))
    return e
