"""Passport readings -> I-129 values. Fixed lookup tables only: the AI never maps countries."""
from datetime import date

# ICAO code -> country name as it should be written on the form.
# UTO "Utopia" is the ICAO specimen country used by the synthetic test set.
COUNTRY_BY_CODE = {"UTO": "UTOPIA", "BGD": "BANGLADESH"}
COUNTRY_BY_DEMONYM = {"UTOPIAN": "UTOPIA", "BANGLADESHI": "BANGLADESH"}

# field id -> (label, I-129 location, PDF page index, PDF field name)
FIELDS = {
    "family_name": ("Family name", "Part 3, Item 3", 1, "Part3_Line2_FamilyName[0]"),
    "given_name": ("Given name", "Part 3, Item 3", 1, "Part3_Line2_GivenName[0]"),
    "middle_name": ("Middle name", "Part 3, Item 3", 1, "Part3_Line2_MiddleName[0]"),
    "dob": ("Date of birth", "Part 3, Item 5", 2, "Line6_DateOfBirth[0]"),
    "sex": ("Sex", "Part 3, Item 5", 2, "Line1_Gender_P3"),
    "country_birth": ("Country of birth", "Part 3, Item 5", 2, "Part3Line4_CountryOfBirth[0]"),
    "province_birth": ("Province of birth", "Part 3, Item 5", 2, "Part4Line3_DProvince[0]"),
    "citizenship": ("Country of citizenship", "Part 3, Item 5", 2, "Part3Line4_CountryOfCitizenship[0]"),
    "passport_no": ("Passport number", "Part 3, Item 6", 2, "Part3Line5_PassportorTravDoc[0]"),
    "passport_issued": ("Passport issued", "Part 3, Item 6", 2, "Line11e_ExpDate[1]"),
    "passport_expires": ("Passport expires", "Part 3, Item 6", 2, "Line11e_ExpDate[0]"),
    "country_issuance": ("Country of issuance", "Part 3, Item 6", 2, "Line_CountryOfIssuance[0]"),
}
ITEM6 = ("passport_no", "passport_issued", "passport_expires", "country_issuance")
PASSPORT_FIELDS = tuple(k for k in FIELDS if k not in ("middle_name", "province_birth"))


def fmt_date(d):
    return d.strftime("%m/%d/%Y") if isinstance(d, date) else None


def country_of_birth(pob):
    if not pob or "," not in pob:
        return None
    return pob.rsplit(",", 1)[1].strip() or None


def build_values(viz, intake):
    """Proposed form values from Model A's reading of the printed page.
    Item 6 is filled only when the intake says the beneficiary is in the U.S."""
    given = viz.get("given_names")
    split = intake.get("name_split") or {}
    if split.get("given") and given and " ".join(x for x in (split.get("given"), split.get("middle")) if x) == given:
        g, m = split["given"], split.get("middle") or None
    else:
        g, m = given, None
    v = {
        "family_name": viz.get("surname"),
        "given_name": g,
        "middle_name": m,
        "dob": fmt_date(viz.get("dob_date")),
        "sex": viz.get("sex"),
        "country_birth": country_of_birth(viz.get("pob")),
        "province_birth": intake.get("province_of_birth") or None,
        "citizenship": COUNTRY_BY_DEMONYM.get(viz.get("nationality") or ""),
        "passport_no": viz.get("passport_no"),
        "passport_issued": fmt_date(viz.get("issue_date")),
        "passport_expires": fmt_date(viz.get("expiry_date")),
        "country_issuance": COUNTRY_BY_CODE.get(viz.get("country_code") or ""),
    }
    if not intake.get("in_us"):
        for k in ITEM6:
            v[k] = None
    return v
