"""Ties the steps together: extract (Model A) -> map -> rule checks -> Model B -> review record."""
import hashlib
import json
import time
from datetime import date, datetime
from pathlib import Path

from . import checks, config, extract, intake, mapping, verify
from .mapping import FIELDS

DATE_KEYS = ("dob_date", "issue_date", "expiry_date")


def record_id(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def log(event, **kw):
    """Session log. Field names, flag counts and names of reviewers only: never PII values."""
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    kw = {k: v for k, v in kw.items() if k in ("record", "field", "action", "by", "flags", "open", "result", "reason")}
    with open(config.LOG_DIR / "session.jsonl", "a") as f:
        f.write(json.dumps({"t": datetime.now().isoformat(timespec="seconds"), "event": event, **kw}) + "\n")


def _ser_ext(ext):
    viz = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in ext["viz"].items()}
    m = ext.get("mrz")
    if m:
        m = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in m.items()}
    return {"viz": viz, "conf": ext["conf"], "mrz": m}


def _deser_ext(s):
    viz = dict(s["viz"])
    for k in DATE_KEYS:
        if viz.get(k):
            viz[k] = date.fromisoformat(viz[k])
    m = s.get("mrz")
    if m:
        m = dict(m)
        for k in ("dob", "expiry"):
            if m.get(k):
                m[k] = date.fromisoformat(m[k])
    return {"viz": viz, "conf": s["conf"], "mrz": m}


def path_for(rid):
    return config.WORK_DIR / f"{rid}.json"


def save(rec):
    config.WORK_DIR.mkdir(parents=True, exist_ok=True)
    path_for(rec["id"]).write_text(json.dumps(rec, indent=1))


def load(rid):
    p = path_for(rid)
    return json.loads(p.read_text()) if p.exists() else None


def process(image_path, use_model_b=True):
    image_path = Path(image_path).resolve()
    rel = str(image_path.relative_to(config.PASSPORT_DIR.resolve()))
    data = intake.load()
    ben = intake.beneficiary(data, rel)
    t0 = time.time()
    ext = extract.extract(image_path)
    values = mapping.build_values(ext["viz"], ben)
    mb, mb_status = None, None
    if use_model_b:
        try:
            mb = verify.verify(image_path, values, ben.get("in_us"))
            mb_status = "ok"
        except verify.VerifierUnavailable as e:
            mb_status = str(e)
    else:
        mb_status = "skipped"
    flags = checks.check_form(values, ext, ben, mb)
    issues = intake.validate(data["petition"], ben, values.get("passport_issued"))
    rec = {
        "id": record_id(image_path), "file": rel, "created": datetime.now().isoformat(timespec="seconds"),
        "seconds": round(time.time() - t0, 1), "in_us": bool(ben.get("in_us")),
        "ext": _ser_ext(ext), "model_b": {"status": mb_status, "results": mb},
        "intake_issues": issues,
        "fields": {k: {"label": FIELDS[k][0], "location": FIELDS[k][1], "value": values.get(k),
                       "original": values.get(k), "flags": flags[k], "resolution": None} for k in FIELDS},
        "signoff": None, "exported": None,
    }
    save(rec)
    log("processed", record=rec["id"], flags=sum(1 for f in flags.values() if f), result=mb_status)
    return rec


def open_flags(rec):
    return [k for k, f in rec["fields"].items() if f["flags"] and not f["resolution"]]


def recheck(rec):
    """Re-run the deterministic checks on current values (after a human correction)."""
    ben = intake.beneficiary(intake.load(), rec["file"])
    values = {k: f["value"] for k, f in rec["fields"].items()}
    mb = rec["model_b"]["results"]
    flags = checks.check_form(values, _deser_ext(rec["ext"]), ben, mb)
    for k, f in rec["fields"].items():
        f["flags"] = flags[k]
    return rec


def resolve(rid, field, action, by, value=None):
    rec = load(rid)
    if rec is None or field not in rec["fields"]:
        raise KeyError("Unknown record or field")
    if rec["signoff"]:
        raise PermissionError("Already signed off. Start a new review to change values.")
    if not (by or "").strip():
        raise ValueError("Reviewer name is required")
    f = rec["fields"][field]
    if action == "correct":
        f["value"] = (value or "").strip().upper() or None
        recheck(rec)
    elif action != "accept":
        raise ValueError("action must be accept or correct")
    f["resolution"] = {"action": action, "by": by.strip(), "at": datetime.now().isoformat(timespec="seconds"),
                       "flags_at_resolution": list(f["flags"])}
    save(rec)
    log("resolved", record=rid, field=field, action=action, by=by.strip())
    return rec


def signoff(rid, name):
    rec = load(rid)
    if open_flags(rec):
        log("signoff_blocked", record=rid, open=len(open_flags(rec)))
        raise PermissionError(f"{len(open_flags(rec))} flagged field(s) still open")
    if rec["intake_issues"]:
        raise PermissionError("Intake questionnaire has problems to fix first")
    if not (name or "").strip():
        raise ValueError("Attorney name is required")
    rec["signoff"] = {"name": name.strip(), "at": datetime.now().isoformat(timespec="seconds")}
    save(rec)
    log("signed_off", record=rid, by=name.strip())
    return rec


def export(rid):
    from . import fill
    rec = load(rid)
    if open_flags(rec) or not rec["signoff"] or rec["intake_issues"]:
        log("export_blocked", record=rid, open=len(open_flags(rec)))
        raise PermissionError("Export blocked: every flag must be resolved and an attorney must sign off")
    data = intake.load()
    ben = intake.beneficiary(data, rec["file"])
    values = {k: f["value"] for k, f in rec["fields"].items()}
    name = f"I-129_{(values.get('family_name') or 'UNKNOWN').replace(' ', '_')}_{rid[:6]}.pdf"
    out = fill.fill(values, data["petition"], ben, config.OUTPUT_DIR / name)
    rec["exported"] = str(out)
    save(rec)
    log("exported", record=rid, by=rec["signoff"]["name"])
    return out
