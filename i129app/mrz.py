"""ICAO 9303 TD3 (passport) MRZ parsing and check-digit validation. Deterministic, no AI."""
import re
from datetime import date

WEIGHTS = (7, 3, 1)
LETTER_FIX = {"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B", "6": "G"}
DIGIT_FIX = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6"}


def _val(c):
    if c.isdigit():
        return int(c)
    if c == "<":
        return 0
    return ord(c) - 55


def check_digit(s):
    return str(sum(_val(c) * WEIGHTS[i % 3] for i, c in enumerate(s)) % 10)


def _force(s, kind):
    fix = DIGIT_FIX if kind == "d" else LETTER_FIX
    return "".join(fix.get(c, c) for c in s)


def clean_lines(text):
    """Pick the two TD3 lines out of raw OCR text."""
    cands = []
    for raw in text.splitlines():
        toks = raw.upper().replace("«", "<").replace("‹", "<").split()
        s = max(toks, key=len) if toks else ""
        s = re.sub(r"[^A-Z0-9<]", "<", s)
        if len(s) >= 30 and s.count("<") >= 2:
            cands.append(s)
    if len(cands) < 2:
        return None
    l1 = next((c for c in cands if c.startswith("P")), cands[0])
    rest = [c for c in cands if c is not l1]
    l2 = rest[-1] if rest else cands[-1]
    l1 = (l1 + "<" * 44)[:44]
    l2 = (l2 + "<" * 44)[:44]
    # Trailing filler on line 1 is often read as C/E/K: normalise after the name ends.
    m = re.search(r"<<<", l1[5:])
    if m:
        cut = 5 + m.start()
        l1 = l1[:cut] + "<" * (44 - cut)
    return l1, l2


def repair_line2(l2):
    """Position-aware OCR repair: digits where digits must be, letters where letters must be."""
    p = list(l2)
    seg = lambda a, b, k: _force("".join(p[a:b]), k)
    out = (l2[0:9] + seg(9, 10, "d") + seg(10, 13, "a") + seg(13, 20, "d") + l2[20]
           + seg(21, 28, "d") + l2[28:42] + seg(42, 44, "d"))
    sex = out[20]
    if sex not in "MFX<":
        sex = {"N": "M", "H": "M", "E": "F", "P": "F"}.get(sex, sex)
    return out[:20] + sex + out[21:]


def _yymmdd(s, future_ok):
    try:
        yy, mm, dd = int(s[0:2]), int(s[2:4]), int(s[4:6])
    except ValueError:
        return None
    cur = date.today().year % 100
    century = 2000 if (future_ok or yy <= cur) else 1900
    try:
        return date(century + yy, mm, dd)
    except ValueError:
        return None


def _name(s):
    return " ".join(w for w in s.split("<") if w)


def parse(l1, l2):
    l1 = l1[:2] + _force(l1[2:5], "a") + _force(l1[5:], "a")  # names hold only letters and <
    l2 = repair_line2(l2)
    sur, _, giv = l1[5:].partition("<<")
    res = {
        "doc_type": l1[0],
        "issuing_state": l1[2:5],
        "surname": _name(sur),
        "given_names": _name(giv),
        "name_truncated": not l1.endswith("<"),
        "passport_no": l2[0:9].replace("<", ""),
        "nationality": l2[10:13],
        "dob": _yymmdd(l2[13:19], future_ok=False),
        "sex": l2[20],
        "expiry": _yymmdd(l2[21:27], future_ok=True),
        "personal_no": l2[28:42].replace("<", ""),
        "line1": l1,
        "line2": l2,
    }
    res["checks"] = {
        "passport_no": check_digit(l2[0:9]) == l2[9],
        "dob": check_digit(l2[13:19]) == l2[19],
        "expiry": check_digit(l2[21:27]) == l2[27],
        "personal_no": check_digit(l2[28:42]) == l2[42],
        "composite": check_digit(l2[0:10] + l2[13:20] + l2[21:43]) == l2[43],
    }
    res["valid"] = all(res["checks"].values())
    return res
