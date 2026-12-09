# I-129 Passport Form Filler (demo build)

Reads a passport image, fills the beneficiary sections of USCIS Form I-129, and flags every value
that an independent check cannot confirm. A person resolves every flag and an attorney signs off
before the form can be exported. **Synthetic data only.** See `PRD_I-129_Passport_Form_Filler.md`.

**Must never:** let a passport-data typo reach a final form without a person seeing it, or send client
data off the device.

## Run
```
pip3 install pypdf pytesseract opencv-python-headless numpy   # plus Tesseract: brew install tesseract
python3 run.py                     # open http://127.0.0.1:8129
python3 tests/seeded_typos.py      # the safeguard proof
```
Optional, demo mode only: `export ANTHROPIC_API_KEY=...` to turn on Model B (Claude). Without it, every
passport field is flagged "Independent AI check not run" and must be checked by eye.
Set `I129_DEMO_MODE=0` for production behaviour (no cloud calls at all).

## How it checks
| Layer | What | Where it runs |
|---|---|---|
| Model A | Tesseract OCR of each printed field + the MRZ | this computer |
| Rules | MRZ check digits, printed page vs. MRZ, date logic, expiry, Item 6 gate, province≠city, name split | this computer, plain code |
| Model B | Claude compares the image with the form values; returns match/mismatch/unreadable as strict JSON | cloud, **demo mode + synthetic folder only** (enforced in `verify.guard`) |
| Person | Accept or correct each flag; attorney sign-off; export blocked until done (enforced server-side) | this computer |

## Governance
Owner: Imtiaz. Approves: attorney of record (sign-off in the app). Reviews flags: paralegal or attorney.
Log: `logs/session.jsonl` records time, record id, field name, action and reviewer. Never PII values.
