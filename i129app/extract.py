"""Model A: local OCR (Tesseract) reading of the passport. Runs fully on-device.

Steps: find the card, straighten it to a fixed size, OCR each printed field from
its known position (visual zone), and OCR the MRZ separately. Returns raw readings;
it never guesses a value it cannot read (unreadable -> None).
"""
import re
from datetime import datetime

import cv2
import numpy as np
import pytesseract

from . import mrz as mrzlib

CARD_W, CARD_H = 1250, 880

# Field boxes on the straightened card (x0, y0, x1, y1), measured on the specimen layout.
BOXES = {
    "doc_type": (380, 113, 470, 155),
    "country_code": (560, 113, 800, 155),
    "passport_no": (895, 113, 1245, 155),
    "surname": (380, 193, 1245, 237),
    "given_names": (380, 273, 1245, 317),
    "nationality": (380, 353, 800, 402),
    "dob": (800, 353, 1245, 397),
    "sex": (380, 433, 545, 477),
    "pob": (560, 433, 1245, 479),
    "issue": (380, 513, 800, 557),
    "expiry": (800, 513, 1245, 557),
    "authority": (380, 593, 1245, 637),
}
MRZ_BOX = (15, 700, 1235, 835)

def _order(pts):
    pts = np.array(pts, dtype="float32")
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], dtype="float32")


def straighten(img):
    """Return the card warped to CARD_W x CARD_H, upright."""
    h, w = img.shape[:2]
    b = cv2.GaussianBlur(img, (9, 9), 0)
    corners = np.array([b[5:20, 5:20].reshape(-1, 3).mean(0), b[5:20, w - 20:w - 5].reshape(-1, 3).mean(0),
                        b[h - 20:h - 5, 5:20].reshape(-1, 3).mean(0), b[h - 20:h - 5, w - 20:w - 5].reshape(-1, 3).mean(0)])
    has_background = corners.std(axis=0).max() < 18
    if has_background:
        bg = corners.mean(axis=0)
        dist = np.linalg.norm(b.astype(float) - bg, axis=2)
        mask = (dist > 40).astype("uint8") * 255
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
        cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if cs:
            c = max(cs, key=cv2.contourArea)
            if cv2.contourArea(c) > 0.3 * h * w:
                box = _order(cv2.boxPoints(cv2.minAreaRect(c)))
                if np.linalg.norm(box[1] - box[0]) < np.linalg.norm(box[3] - box[0]):
                    box = np.roll(box, -1, axis=0)
                dst = np.array([[0, 0], [CARD_W - 1, 0], [CARD_W - 1, CARD_H - 1], [0, CARD_H - 1]], dtype="float32")
                card = cv2.warpPerspective(img, cv2.getPerspectiveTransform(box, dst), (CARD_W, CARD_H))
                return _upright(card)
    return _upright(cv2.resize(img, (CARD_W, CARD_H)))


def _upright(card):
    """The MRZ (light band, bottom) must be at the bottom; flip 180 if the header is at the bottom."""
    g = cv2.cvtColor(card, cv2.COLOR_BGR2GRAY)
    if g[:70].mean() > g[-70:].mean() + 40:
        return cv2.rotate(card, cv2.ROTATE_180)
    return card


def _variants(crop):
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    g = cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX)
    otsu = lambda x: cv2.threshold(x, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    yield g
    yield otsu(g)
    yield otsu(cv2.medianBlur(g, 5))
    n = cv2.fastNlMeansDenoising(g, None, 25, 7, 21)
    yield n
    yield otsu(n)


VALID = {
    "doc_type": r"P",
    "country_code": r"[A-Z]{3}",
    "passport_no": r"[A-Z0-9]{6,9}",
    "surname": r"[A-Z][A-Z' -]*[A-Z]",
    "given_names": r"[A-Z][A-Z' -]*[A-Z]",
    "nationality": r"[A-Z]{4,}",
    "sex": r"[MFX]",
    "pob": r"[A-Z][A-Z' .-]*, [A-Z][A-Z ]*[A-Z]",
    "dob": r"\d{2} [A-Z]{3} \d{4}",
    "issue": r"\d{2} [A-Z]{3} \d{4}",
    "expiry": r"\d{2} [A-Z]{3} \d{4}",
    "authority": r"[A-Z][A-Z ]*[A-Z]",
}


def _clean(key, t):
    t = re.sub(r"[^A-Z0-9',. -]", " ", t.upper())
    t = re.sub(r"\s+", " ", t).strip(" ,.-")
    if key == "passport_no":
        toks = [x for x in t.split() if len(x) >= 6]
        t = max(toks, key=len) if toks else t
    elif key in ("dob", "issue", "expiry"):
        m = re.search(r"([0-9OQD]{2}) ?([A-Z]{3}) ?([0-9OQD]{4})", t)
        if m:
            fx = lambda x: x.replace("O", "0").replace("Q", "0").replace("D", "0")
            t = f"{fx(m.group(1))} {m.group(2)} {fx(m.group(3))}"
    elif key == "sex":
        m = re.match(r"([MFX])\b", t)
        t = m.group(1) if m else t
    elif key == "pob":
        t = re.sub(r"\s*,\s*", ", ", t)
    return t


def _read_field(card, key):
    """OCR one field several ways; keep only readings that look valid; majority vote.
    Returns (text or None, agreement 0-100)."""
    x0, y0, x1, y1 = BOXES[key]
    crop = card[y0:y1, x0:x1]
    votes = {}
    total = 0
    for v in _variants(crop):
        t = _clean(key, pytesseract.image_to_string(v, config="--psm 7"))
        total += 1
        if re.fullmatch(VALID[key], t):
            votes[t] = votes.get(t, 0) + 1
    if not votes:
        return None, 0.0
    best = max(votes.items(), key=lambda kv: kv[1])
    return best[0], round(100.0 * best[1] / total, 1)


def _ocr(img, psm, whitelist=None):
    cfg = f"--psm {psm}"
    if whitelist:
        cfg += f' -c tessedit_char_whitelist="{whitelist}"'
    return pytesseract.image_to_string(img, config=cfg)


def parse_date(s):
    if not s:
        return None
    m = re.search(r"([0-9OQD]{1,2})\s*([A-Z]{3})\s*([0-9OQD]{4})", s.upper())
    if not m:
        return None
    fix = lambda x: x.replace("O", "0").replace("Q", "0").replace("D", "0")
    try:
        return datetime.strptime(f"{fix(m.group(1))} {m.group(2)} {fix(m.group(3))}", "%d %b %Y").date()
    except ValueError:
        return None


def read_mrz(card):
    x0, y0, x1, y1 = MRZ_BOX
    crop = card[y0:y1, x0:x1]
    best = None
    for v in _variants(crop):
        lines = mrzlib.clean_lines(_ocr(v, 6, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"))
        if not lines:
            continue
        parsed = mrzlib.parse(*lines)
        score = sum(parsed["checks"].values())
        if best is None or score > sum(best["checks"].values()):
            best = parsed
        if parsed["valid"]:
            break
    return best


ANCHORS = {  # label word -> its top-left corner on the straightened specimen card
    "TYPE": (446, 99), "COUNTRY": (571, 99), "PASSPORT": (912, 99), "SURNAME": (391, 179),
    "SUMAME": (391, 179), "GIVEN": (391, 259), "NATIONALITY": (392, 338), "SEX": (391, 419),
    "PLACE": (572, 418), "AUTHORITY": (390, 578), "MINISTRY": (393, 603), "TESTING": (619, 603),
    "AUTORITE": (485, 579), "PRENOMS": (520, 259), "PHOTO": (111, 476),
}


def align_by_anchors(img):
    """Find printed labels on the page and map them onto the known card layout."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    d = pytesseract.image_to_data(g, config="--psm 11", output_type=pytesseract.Output.DICT)
    src, dst, used = [], [], set()
    for i, w in enumerate(d["text"]):
        key = re.sub(r"[^A-Z]", "", w.upper())
        if key in ANCHORS and key not in used and float(d["conf"][i]) > 40:
            used.add(key)
            src.append((d["left"][i], d["top"][i]))
            dst.append(ANCHORS[key])
    if len(src) < 4:
        return None
    M, _ = cv2.estimateAffinePartial2D(np.float32(src), np.float32(dst), method=cv2.RANSAC, ransacReprojThreshold=12)
    if M is None:
        return None
    return cv2.warpAffine(img, M, (CARD_W, CARD_H), borderValue=(255, 255, 255))


def _brighten(img):
    p97 = float(np.percentile(img, 97))
    if p97 >= 200:
        return img
    return np.clip(img.astype(float) * 255.0 / max(p97, 1.0), 0, 255).astype("uint8")


def _read_card(card):
    viz, conf = {}, {}
    for key in BOXES:
        viz[key], conf[key] = _read_field(card, key)
    m = read_mrz(card)
    score = sum(1 for v in viz.values() if v) + (5 if m and m["valid"] else 0)
    if m and m["valid"]:
        # Reward readings that agree with the check-digit-valid MRZ.
        norm = lambda x: re.sub(r"[^A-Z]+", " ", (x or "").upper()).strip()
        score += 3 * sum([
            viz.get("passport_no") == m["passport_no"],
            norm(viz.get("surname")) == norm(m["surname"]),
            norm(viz.get("given_names")) == norm(m["given_names"]),
            viz.get("sex") == m["sex"],
            parse_date(viz.get("dob")) == m["dob"],
            parse_date(viz.get("expiry")) == m["expiry"],
        ])
    return viz, conf, m, score


def extract(path):
    """Model A. Tries up to three alignments of the card and keeps the one that reads best."""
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError(f"Cannot read image: {path}")
    bright = _brighten(img)
    best = None
    for make in (lambda: straighten(bright), lambda: align_by_anchors(bright),
                 lambda: straighten(img)):
        card = make()
        if card is None:
            continue
        viz, conf, m, score = _read_card(card)
        if best is None or score > best[4]:
            best = (card, viz, conf, m, score)
        if score >= len(BOXES) - 1 + 5 + 18:
            break
    card, viz, conf, m, _ = best
    for k in ("dob", "issue", "expiry"):
        viz[k + "_date"] = parse_date(viz[k])
    return {"viz": viz, "conf": conf, "mrz": m, "card": card}
