"""Write approved values into the clean USCIS I-129 template."""
import hashlib
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, BooleanObject, TextStringObject

from . import config
from .mapping import FIELDS


class TemplateError(Exception):
    pass


def check_template(path=None):
    path = Path(path or config.FORM_TEMPLATE)
    if not path.exists():
        raise TemplateError(f"I-129 template not found at {path}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != config.FORM_TEMPLATE_SHA256:
        raise TemplateError("I-129 template has changed since it was verified (checksum mismatch). "
                            "Re-download from uscis.gov and do not open it in Preview.")
    return path


# Intake fields (Part 1 / Part 2 / Part 3) -> (page index, PDF field name)
INTAKE_TEXT = {
    "company_name": (0, "Line3_CompanyorOrgName[0]"),
    "street": (0, "Line7b_StreetNumberName[0]"),
    "unit_number": (0, "Line3_AptSteFlrNumber[0]"),
    "city": (0, "Line_CityTown[0]"),
    "zip": (0, "P1_Line3_ZipCode[0]"),
    "state": (0, "P1_Line3_State[0]"),
    "daytime_phone": (0, "Line2_DaytimePhoneNumber1_Part8[0]"),
    "email": (0, "Line9_EmailAddress[0]"),
    "fein": (0, "TextField1[0]"),
    "classification": (1, "Part2_ClassificationSymbol[0]"),
    "receipt_number": (1, "Line1_ReceiptNumber[0]"),
    "workers": (1, "TtlNumbersofWorker[0]"),
}
BASIS = {"new": "new[0]", "continuation": "continuation[0]", "previouschange": "previouschange[0]",
         "concurrent": "concurrent[0]", "change": "change[0]", "amended": "amended[0]"}
BENEFICIARY_INTAKE_TEXT = {
    "date_of_last_arrival": (2, "Part3Line5_DateofArrival[0]"),
    "i94_number": (2, "Part3Line5_ArrivalDeparture[0]"),
    "status_expires": (2, "Line11h_DateStatusExpires[0]"),
    "current_status": (2, "Line11g_CurrentNon[0]"),
}


def _set_button(page, name, on=True):
    for a in page.get("/Annots") or []:
        w = a.get_object()
        if str(w.get("/T")) == name:
            states = [k for k in w["/AP"]["/N"].keys() if k != "/Off"]
            state = NameObject(states[0]) if on and states else NameObject("/Off")
            w[NameObject("/AS")] = state
            w[NameObject("/V")] = state
            return True
    return False


def _set_text(page, name, value):
    for a in page.get("/Annots") or []:
        w = a.get_object()
        if str(w.get("/T")) == name:
            w[NameObject("/V")] = TextStringObject(str(value))
            return True
    return False


def fill(values, petition, beneficiary_intake, out_path):
    tpl = check_template()
    reader = PdfReader(str(tpl))
    if reader.is_encrypted:
        reader.decrypt("")
    writer = PdfWriter(clone_from=reader)
    af = writer._root_object["/AcroForm"]
    if "/XFA" in af:
        del af["/XFA"]  # use the standard form fields so every viewer shows the values
    af[NameObject("/NeedAppearances")] = BooleanObject(True)
    pages = writer.pages
    missing = []

    def text(pi, name, value):
        if value in (None, ""):
            return
        if not _set_text(pages[pi], name, value):
            missing.append(name)

    for k, (_, _, pi, name) in FIELDS.items():
        if k == "sex":
            if values.get("sex") in ("M", "F"):
                _set_button(pages[pi], "Line1_Gender_P3[0]" if values["sex"] == "M" else "Line1_Gender_P3[1]")
            continue
        text(pi, name, values.get(k))
    p = petition
    text(0, "Line3_CompanyorOrgName[0]", p.get("company_name"))
    for key, (pi, name) in INTAKE_TEXT.items():
        if key != "company_name":
            text(pi, name, p.get(key))
    if p.get("unit_type") in ("ste", "apt", "flr"):
        _set_button(pages[0], {"ste": "Line3_Unit[0]", "apt": "Line3_Unit[1]", "flr": "Line3_Unit[2]"}[p["unit_type"]])
    _set_button(pages[0], "P1Line6_Yes[0]" if p.get("nonprofit") else "P1Line6_No[0]")
    if p.get("basis") in BASIS:
        _set_button(pages[1], BASIS[p["basis"]])
    if p.get("requested_action") in "ABCDEF" and p.get("requested_action"):
        _set_button(pages[1], f"P2Checkbox4[{'ABCDEF'.index(p['requested_action'])}]")
    _set_button(pages[1], "P3Line1_Checkbox[1]")  # named beneficiary (v1 supports one named beneficiary)
    if beneficiary_intake.get("in_us"):
        for key, (pi, name) in BENEFICIARY_INTAKE_TEXT.items():
            text(pi, name, beneficiary_intake.get(key))
    if missing:
        raise TemplateError(f"Fields not found in template: {missing}")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        writer.write(f)
    return out_path


def read_back(path):
    """Read the values actually written to a filled PDF (used by tests and the export check)."""
    r = PdfReader(str(path))
    out = {}
    for pi, page in enumerate(r.pages[:3]):
        for a in page.get("/Annots") or []:
            w = a.get_object()
            t = w.get("/T")
            if t is not None and w.get("/V") not in (None, ""):
                out[str(t)] = str(w.get("/V"))
    return out
