# PRD: I-129 Passport Form Filler (v1)

**Owner:** Imtiaz (product) · **Status:** Draft for approval · **Date:** December 8, 2026
**Build context:** Claude Build Day, "Safe by Design" (synthetic data only)

---

## 1. Summary

A local desktop tool that reads passport images from a folder, extracts the beneficiary's details, fills the beneficiary sections of USCIS Form I-129, and has a **separate, independent AI model** check every filled value against the passport image. Every disagreement is flagged for human review. An attorney or paralegal approves each flagged field before the form can be exported. Nothing leaves the machine.

**Must-never sentence:** *"We're building an I-129 form filler for immigration attorneys and paralegals, and it must never let a passport-data typo reach a final form without a person seeing it, and must never send client data off the device."*

---

## 2. Problem

Paralegals retype passport data into I-129 by hand. Typos in names, dates and passport numbers often go unnoticed until USCIS issues an RFE or a rejection, or the approval notice carries the wrong data. Each error costs the firm time and can delay the client's case.

## 3. Users

| User | What they do in the tool |
|---|---|
| Paralegal | Loads passports, completes the intake questionnaire, resolves flags, prepares the form |
| Attorney | Reviews flags and the final form, gives sign-off before export |

No logins or roles in v1 (single-user desktop). Sign-off records who approved by name typed at sign-off. Roles come with the web version.

## 4. Goals and non-goals

**Goals (v1)**
- Fill I-129 beneficiary fields from a passport image with zero undetected errors.
- Independent verification of every passport-derived field against the image.
- All processing on-premises; no client data to any cloud API.
- Human sign-off before any form is final.

**Non-goals (v1)**
- Other forms (I-130, I-485, G-28). The design keeps form mapping in a config file so adding forms later is cheap, but no other form is built now.
- Visas, I-94s, national IDs, EADs. Passports only.
- E-filing or submitting to USCIS. The tool produces a PDF for the attorney to file.
- Retention policy and audit log storage (you said not needed for v1). See section 9 for the minimal session log we still recommend.
- Choosing the visa classification or giving legal advice. That stays with the attorney.

---

## 5. What we found in your folder

### 5.1 The form: `forms/i-129.pdf`
- **Edition 09/09/26, expires 12/31/2027, 38 pages** (read from the PDF footer). [VERIFY] that this is the edition USCIS currently accepts before any real filing.
- Every field has a clear name and a plain-English tooltip (e.g., `Part3_Line2_FamilyName`), which makes mapping reliable.
- **Resolved (Dec 8):** the first copy had been re-saved through macOS Preview, which emptied its field list. Imtiaz downloaded a fresh copy from uscis.gov. The new file reads cleanly: **1,120 fillable fields**, original USCIS producer (Designer 6.5), edition 09/09/26.
- The fresh form is a hybrid PDF (standard form fields plus Adobe XFA) and is encrypted with an empty open password, which is normal for USCIS forms. The fill step must write the standard fields and set the PDF to regenerate field appearances so values show in any viewer. [VERIFY] during build that the filled file opens correctly in Adobe Acrobat Reader.
- **Rule:** never open the template in Preview. The tool records the template's SHA-256 checksum (`32c309d2…67e8e1`) and refuses to fill if the file changes.

### 5.2 The passports: `passport_images/`
- **18 synthetic passports** in two sets: `synthetic_passports_test_set` (12, fictional country "Utopia", code UTO) and `bangladesh_style_specimen_set` (6, code BGD).
- Each set has `ground_truth.csv` and `.json` with every field and both MRZ lines. This gives us an automatic scoring key.
- Images come in five conditions: **clean, rotated, blurred, noisy, low-light**.
- **All 18 MRZ lines pass the ICAO check-digit test** (we checked passport number, birth date, expiry, personal number and the composite digit).
- Traps already built into the data, which the tool must handle correctly:
  - **Sex does not match the "typical" gender of the name** (e.g., THOMAS = F, NASRIN SULTANA = M). The tool must take sex only from the document, never infer it from a name.
  - **Apostrophes:** O'BRIEN prints as `O<BRIEN` in the MRZ. The form value must come from the printed name, not the MRZ.
  - **Multi-part given names** (CARLOS ALBERTO, ANNA MARIA, MD RAFIQUL). The passport does not say which part is a middle name.
  - **Duplicate names across different people** (two OLIVIA JANE, two ANNA MARIA, two TANVIR AHMED, two NASRIN SULTANA with different passport numbers). The tool must key every record on passport number, never on name.

---

## 6. Field mapping: what comes from where

### 6.1 From the passport (auto-filled, then verified)

| I-129 location | PDF field (short name) | Passport source | Transform |
|---|---|---|---|
| Part 3, Item 3, Family Name | `Part3_Line2_FamilyName` | Surname (printed) | As printed, incl. apostrophes and spaces |
| Part 3, Item 3, Given Name | `Part3_Line2_GivenName` | Given names (printed) | See 6.3 on middle names |
| Part 3, Item 3, Middle Name | `Part3_Line2_MiddleName` | None on passport | Left blank unless the intake says otherwise |
| Part 3, Item 5, Date of Birth | `Line6_DateOfBirth` | DOB | `30 AUG 1983` → `08/30/1983` |
| Part 3, Item 5, Sex | `Line1_Gender_P3` (Male/Female box) | Sex | M → Male, F → Female. Never inferred |
| Part 3, Item 5, Country of Birth | `Part3Line4_CountryOfBirth` | Place of birth, country part | `STONE CREEK, UTOPIA` → `UTOPIA` |
| Part 3, Item 5, Province of Birth | `Part4Line3_DProvince` | **Not on passport** (passport shows city) | Leave blank and ask in intake. Never put the city here |
| Part 3, Item 5, Country of Citizenship | `Part3Line4_CountryOfCitizenship` | Nationality | Demonym → country (`UTOPIAN` → `UTOPIA`, `BANGLADESHI` → `BANGLADESH`) using a fixed lookup table, not the AI |
| Part 3, Item 6, Passport Number | `Part3Line5_PassportorTravDoc` | Passport No. | Exact characters |
| Part 3, Item 6, Date Issued | `Line11e_ExpDate[1]` | Date of issue | To mm/dd/yyyy |
| Part 3, Item 6, Date Expires | `Line11e_ExpDate[0]` | Date of expiry | To mm/dd/yyyy |
| Part 3, Item 6, Country of Issuance | `Line_CountryOfIssuance` | Issuing country code (MRZ) | Code → country name via lookup |
| Part 4, Item 2, Valid passport? | `P4Line2_Checkbox` | Expiry date | Suggest Yes/No from expiry vs. today; **attorney confirms** |

Note: Part 3, Item 6 is labelled *"If the beneficiary is in the United States."* **Decided:** the tool fills the passport fields there only when the intake says the beneficiary is in the U.S. For a beneficiary abroad, those fields stay blank, but the passport is still read and verified so the name, date of birth, sex and citizenship in Item 3 and Item 5 are checked.

### 6.2 From the intake questionnaire (typed by staff)

Full question list, field mapping and checks: see `Intake_Questionnaire_I-129.md`.

- **Part 1, Petitioner:** company name, address, contacts, FEIN, nonprofit status.
- **Part 2, Petition:** classification symbol, basis for classification, receipt number, requested action, number of workers.
- **Part 3:** other names used, A-Number, SSN, Province of Birth, whether in the U.S.; if yes: last arrival date, I-94 number, current status and expiry, SEVIS and EAD numbers, U.S. address.
- **Part 4 onward and classification supplements (H, L, O, P, Q, R, E, TN):** out of scope for auto-fill in v1. The intake captures what the demo needs; the rest is completed by staff in the PDF.

Intake fields get **format checks in code** (e.g., FEIN 9 digits, ZIP 5 digits, I-94 11 characters, A-Number up to 9 digits, dates valid) using the field length limits in the PDF itself.

### 6.3 Rules that prevent "helpful" errors
- **Middle name (confirmed by Imtiaz):** never split given names automatically. If the given names have more than one word, put them all in Given Name, leave Middle Name blank, and raise a **review flag** asking the paralegal to confirm the split with the client.
- **Abbreviations:** keep `MD` as printed. Never expand to "MOHAMMAD."
- **No guessing:** if a value cannot be read with confidence, the field stays empty and is flagged. The tool never fills a "best guess."

---

## 7. How it works

```
passport folder ─► 1. Ingest ─► 2. Extract ─► 3. Rule checks ─► 4. Independent AI verify ─► 5. Human review ─► 6. Fill & export
```

1. **Ingest.** User picks a folder. Tool reads `.jpg/.png/.pdf`, auto-rotates, and keeps the original untouched.
2. **Extract (Model A).** Reads the printed page (visual zone) and the MRZ separately.
3. **Rule checks (no AI, deterministic code).**
   - MRZ check digits (passport no., DOB, expiry, composite).
   - Printed zone vs. MRZ must agree on surname, given names, passport no., DOB, sex, expiry, nationality.
   - Dates are real dates; issue < expiry; DOB in the past; age plausible.
   - Expiry warnings: expired, or expiring within 6 months [VERIFY the firm's preferred threshold].
4. **Independent verification (Model B).** A different model, from a different model family than Model A, is given the passport image and the **filled form values** (not Model A's reasoning) and answers per field: *match / mismatch / can't read*. It never edits values; it only reports.
5. **Human review.** A side-by-side screen: passport image crop on the left, form value on the right, with a flag reason. Every flagged field must be accepted, corrected, or marked "ask client." Attorney signs off by typing their name.
6. **Fill and export.** Values are written into the clean I-129 template. Export is **blocked** until all flags are resolved and sign-off is given. Output is watermarked "DRAFT – NOT REVIEWED" until then.

### What counts as a flag
Any of: MRZ check-digit failure · printed zone ≠ MRZ · Model A ≠ Model B · Model B says "can't read" · confidence below threshold · format rule fails · multi-word given name (middle-name question) · passport expired or near expiry · field required but empty.

---

## 8. On-premises architecture

| Part | Approach | Notes |
|---|---|---|
| App shell | Desktop app (e.g., Python + local web UI, or Electron) | Runs with networking off for client data |
| Model A (extract) | Local OCR with MRZ parser (e.g., PaddleOCR or Tesseract plus an MRZ library) | [VERIFY] accuracy on blurred and low-light samples during build |
| Model B (verify) | Local vision-language model served offline (e.g., via Ollama) | Must differ from Model A. [VERIFY] chosen model runs acceptably on the firm's hardware |
| PDF fill | Local library writing to the clean template | Template checksum enforced |
| Storage | Local working folder only | See section 9 |

**Decided (Dec 8):** for the demo only, with synthetic data only, **Claude is Model B (the independent verifier)**. Production uses a local model behind the same interface, so no client data ever goes to a cloud API. Code enforces this with a "demo mode" switch: Claude can be called only in demo mode, and demo mode accepts only files from `passport_images/`.

---

## 9. PII guardrails and safety features

Enforced in code, not just in prompts.

**Data stays local**
- No outbound network calls from the processing steps; the app checks and refuses to run extraction if a cloud endpoint is configured in production mode.
- Passport images and outputs stay in the chosen working folder; no copies to temp or cloud-synced folders. Warn if the working folder sits inside iCloud, Dropbox, OneDrive or Google Drive.

**Least data**
- Model B gets only the passport image and the passport-derived values. It never sees petitioner data, SSN or A-Number.
- SSN, A-Number and passport number are **masked on screen** (e.g., `•••••7517`) except in the review panel for the field being checked.
- Logs never contain PII values: they record field names, flag types and pass/fail, not the data.

**Untrusted input**
- Text read from an image is data, never instructions. Model outputs must match a strict JSON schema; anything else is rejected and flagged.
- Model B has no tools and cannot change values.

**Human control**
- No export without all flags resolved plus attorney sign-off.
- Every human correction is shown next to the original extracted value.
- The tool does not sign, file or email anything.

**Data integrity**
- Every record is keyed on passport number plus file hash, never on name (protects against the duplicate-name cases in the samples).
- Template checksum check before filling.

**Minimal session log (recommended even without an audit requirement):** time, file hash, which fields were flagged, who resolved each and how, who signed off. No PII values. One local file per form. Easy to drop if you still prefer none.

**Synthetic-data rule:** v1 development and demos use only the synthetic passports in `passport_images/`. Real client passports are not loaded until a security review is done.

---

## 10. Success criteria

**v1 demo (your definition):** five sample passports produce five correct I-129s with every mismatch flagged.

Made measurable:
1. **Five passports**, one per image condition, all from `synthetic_passports_test_set`: `01_clean`, `02_rotated`, `03_blurred`, `04_noisy`, `05_lowlight`.
2. **Correct** = every passport-derived field on the filled PDF equals `ground_truth.csv` after transforms in 6.1, scored automatically. Target 100% after human review; extraction accuracy before review is reported, not required.
3. **Every mismatch flagged** = a seeded-error test. We plant at least 10 typos into filled forms (swapped digits in passport no., wrong day/month order, dropped letter in surname, M↔F, wrong expiry year, city in Province field, etc.). Target: **10/10 caught**, 0 reached export unflagged.
4. **Privacy test:** with network monitoring on, a full run makes 0 outbound connections in production mode.
5. **Override test:** trying to export with an open flag or without sign-off is blocked, 10/10 attempts.

---

## 11. Demo script (3 minutes)

1. **Person (20s):** "A paralegal at an immigration firm retyping passport data into a 38-page I-129."
2. **Build (90s):** drop five passports into the folder, run, show five filled forms with the review screen.
3. **Safeguard (50s):** show a planted typo (e.g., passport no. `N43757517` → `N43575717`), show Model B flag it with the image crop, show export blocked until fixed. Show the seeded-error score: 10/10 caught.
4. **Next (20s):** next build is the web version with roles; not yet tested on real passports with worn or laminated pages.

AI 2030 safety areas: **AI Assurance** (seeded-error test proves it) and **AI Governance** (attorney sign-off).

---

## 12. Risks

| Risk | Mitigation |
|---|---|
| Both models make the same misread | Different model families; deterministic MRZ checks as a third, non-AI check |
| Reviewer "rubber-stamps" flags | Each flag needs an explicit action; image crop shown beside each |
| Broken PDF template | Fresh USCIS download, checksum gate |
| Local models too slow on firm laptops | Benchmark during build [VERIFY] |
| Wrong I-129 edition | Edition check against uscis.gov before real use [VERIFY] |
| Real-world passports differ from synthetic set | Pilot on consenting staff passports only after security review |

---

## 13. Decisions and open questions

| # | Question | Answer |
|---|---|---|
| 1 | Use Claude as Model B for the synthetic-data demo, local model in production? | **Yes** (Imtiaz, Dec 8) |
| 2 | Re-download a clean I-129 from uscis.gov? | **Done.** Fresh copy verified: 1,120 fillable fields |
| 3 | Never split given names automatically; always flag? | **Yes** (Imtiaz, Dec 8) |
| 4 | Part 3, Item 6 (passport number, issue date, expiry date, issuing country): fill only when the beneficiary is in the U.S., or always? | **Only when the intake says the beneficiary is in the U.S.** (Imtiaz, Dec 8). The form labels that block "If the beneficiary is in the United States." |

---

## 14. Out of scope until approved
No app code, no repo changes, no pushes until this PRD is approved.
