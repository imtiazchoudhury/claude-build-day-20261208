# Intake Questionnaire: I-129 Passport Form Filler (v1)

**Companion to:** PRD_I-129_Passport_Form_Filler.md · **Status:** Draft for approval · **Date:** December 8, 2026

**What it's for:** the passport covers only part of I-129. This questionnaire collects everything else the tool fills in Parts 1–3. Staff complete it in the app's intake screen, one per beneficiary.

**How to read it**
- **Fills** gives the I-129 field the answer goes into (field names taken from the fresh USCIS PDF, edition 09/09/26).
- **Max** is the character limit built into the PDF field. The app enforces it.
- **Check** is the validation the app runs in code before the answer is accepted.
- Nothing here asks for the passport data. That comes from the image and is verified separately.
- Optional questions can be left blank. The app never fills a blank with a guess.

---

## Section A. Petitioner (I-129 Part 1)

| # | Question | Fills | Max | Check | Required |
|---|---|---|---|---|---|
| A1 | Is the petitioner a company/organization or an individual? | Decides A2 vs. A3 | | One choice | Yes |
| A2 | Company or organization legal name | `Line3_CompanyorOrgName` | | Not empty | If company |
| A3 | Individual petitioner: family, given and middle name | `Line1_FamilyName`, `Line1_GivenName`, `Line1_MiddleName` | | Letters, spaces, hyphens, apostrophes | If individual |
| A4 | In care of name | `Line7a_InCareofName` | 34 | | No |
| A5 | Street number and name | `Line7b_StreetNumberName` | 34 | Not empty | Yes |
| A6 | Apt / Ste / Flr and number | `Line3_Unit` box + `Line3_AptSteFlrNumber` | 6 | Number only if a box is picked | No |
| A7 | City or town | `Line_CityTown` | 40 | | Yes |
| A8 | State (U.S.) | `P1_Line3_State` | | From the PDF's own list | If U.S. |
| A9 | ZIP code | `P1_Line3_ZipCode` | 5 | Exactly 5 digits | If U.S. |
| A10 | Province / postal code / country (non-U.S. address) | `P1_Line3_Province`, `P1_Line3_PostalCode`, `P1_Line3_Country` | 20 / 9 / | | If non-U.S. |
| A11 | Daytime phone | `Line2_DaytimePhoneNumber1_Part8` | 15 | Digits only | Yes |
| A12 | Mobile phone | `Line3_MobilePhoneNumber1_Part8` | 15 | Digits only | No |
| A13 | Email | `Line9_EmailAddress` | | Valid email format | No |
| A14 | FEIN | `TextField1` | | 9 digits [VERIFY field limit] | If company |
| A15 | Nonprofit tax-exempt or governmental research organization? | `P1Line6_Yes` / `P1Line6_No` | | Yes or No | Yes |
| A16 | Individual IRS tax number | `Line3_TaxNumber` | 9 | 9 digits | If individual |
| A17 | Petitioner U.S. SSN | `Line4_SSN` | 9 | 9 digits; masked on screen | If individual, if any |

## Section B. Petition details (I-129 Part 2)

These are legal choices. The app records the attorney's answer; it never suggests one.

| # | Question | Fills | Max | Check | Required |
|---|---|---|---|---|---|
| B1 | Requested nonimmigrant classification symbol (e.g., H-1B) | `Part2_ClassificationSymbol` | | Not empty | Yes |
| B2 | Basis for classification (one): new employment · continuation without change · change in previously approved employment · new concurrent employment · change of employer · amended petition | `new` / `continuation` / `previouschange` / `concurrent` / `change` / `amended` | | Exactly one | Yes |
| B3 | Most recent petition/application receipt number for the beneficiary, or "None" | `Line1_ReceiptNumber` | 13 | 13 characters or the word "None" [VERIFY receipt format] | Yes |
| B4 | Requested action (one of the six options A–F on the form) | `P2Checkbox4` [0–5] | | Exactly one | Yes |
| B5 | Total number of workers in this petition | `TtlNumbersofWorker` | 7 | Whole number ≥ 1 | Yes |

v1 handles one named beneficiary per petition. If B5 is more than 1, the app warns that Attachment-1 must be completed by hand.

## Section C. Beneficiary (I-129 Part 3, items not on the passport)

| # | Question | Fills | Max | Check | Required |
|---|---|---|---|---|---|
| C1 | Named or unnamed beneficiary? (Unnamed is for H-2A/H-2B only) | `P3Line1_Checkbox` | | One choice | Yes |
| C2 | Entertainment group name | `Part7LineD_Emp1Name` | | | If a group |
| C3 | Confirm how the passport's given names split into Given and Middle name | `Part3_Line2_GivenName`, `Part3_Line2_MiddleName` | | Joined result must equal the passport's given names exactly | If more than one given name |
| C4 | Other names used (nicknames, aliases, maiden, prior marriages), up to 3 | `Line3_FamilyName1–3`, `Line3_GivenName1–3`, `Line3_MiddleName1–3` | | | No |
| C5 | Province of birth (the passport shows only the city) | `Part4Line3_DProvince` | 20 | Must not just repeat the city name without staff confirming | No |
| C6 | A-Number | `Line1_AlienNumber` | 9 | Up to 9 digits; masked on screen | If any |
| C7 | Beneficiary U.S. SSN | `Line5_SSN` | 9 | 9 digits; masked on screen | If any |
| C8 | **Is the beneficiary in the United States now?** | Gate for C9–C16 and the passport fields in Item 6 | | Yes or No | Yes |

### If C8 = Yes (I-129 Part 3, Items 6 and 7)

When C8 is Yes, the app also fills the passport number, issue date, expiry date and issuing country in Item 6 from the verified passport data.

| # | Question | Fills | Max | Check | Required |
|---|---|---|---|---|---|
| C9 | Date of last arrival | `Part3Line5_DateofArrival` | | Valid mm/dd/yyyy, not in the future | Yes |
| C10 | I-94 arrival-departure record number | `Part3Line5_ArrivalDeparture` | 11 | Exactly 11 characters | Yes |
| C11 | Current nonimmigrant status | `Line11g_CurrentNon` | | From the PDF's own list | Yes |
| C12 | Date status expires, or D/S | `Line11h_DateStatusExpires` | | Valid date or "D/S" | Yes |
| C13 | SEVIS number | `Line5_SEVIS` | | | If any |
| C14 | EAD number | `Line5_EAD` | | | If any |
| C15 | Current U.S. residential street address (no P.O. Box) | `Line8a_StreetNumberName`, `Line6_Unit`, `Line6_AptSteFlrNumber` | 34 / / 6 | Rejects "P.O. Box" / "PO Box" | If applicable |
| C16 | City, state, ZIP | `Line8d_CityTown`, `Line8e_State`, `Line8f_ZipCode` | 40 / / 5 | ZIP 5 digits | If applicable |

## Section D. Cross-checks the app runs on intake answers

- Passport expiry vs. C12 (status expiry): warn if the passport expires before the requested status period. [VERIFY wording with attorney]
- C9 arrival date must be after the passport issue date.
- C3 split must rebuild the passport's given names exactly, letter for letter.
- If C8 = No, all of C9–C16 must be blank.
- Every answer is shown on the final review screen next to its I-129 field before sign-off.

## Out of scope for this questionnaire (v1)

Part 4 onward (processing information, consulate, prior petitions), Part 5 (job details and wages), the classification supplements (H, L, O, P, Q, R, E, Trade Agreement) and Attachment-1. Staff complete these directly in the PDF after export.

---

## Appendix: demo intake (synthetic)

For the demo, one fictional petitioner is reused for all five passports. Every value below is invented.

| Field | Value |
|---|---|
| Company | Example Robotics Test Co. |
| Address | 100 Sample Street, Ste 5, New York, NY 10001 |
| Daytime phone | 2125550100 |
| FEIN | 000000000 |
| Nonprofit | No |
| Classification | H-1B |
| Basis | New employment |
| Receipt number | None |
| Requested action | A (notify the office in Part 4) |
| Workers | 1 |
| In the U.S.? | Mix: passports 01, 03, 05 = Yes; 02, 04 = No (exercises both paths) |
| In-U.S. details | Fictional arrival dates, I-94 `00000000001`–`00000000003`, status F-1, D/S |
