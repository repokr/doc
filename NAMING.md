# File naming rules

These rules apply to **new** files only. Existing files are not renamed.

## General

- **A file name, once pushed, never changes.** Its URL may already be cited. Even a typo stays as it is.
- New file names use only ASCII letters, digits, `-` and `_`, and start with a letter or digit. No spaces, parentheses, `&` or Korean characters.
- Dates are written `YYYYMMDD`.
- The extension is lower-case `.pdf`.
- URLs are case-sensitive, so the prefixes below must be written exactly in the case shown.

## Patterns

| Kind | Pattern | Examples |
|---|---|---|
| KFTC or other agency press release | `pressYYYYMMDD[_Topic].pdf` (lower-case `press`; English version `_EN`; a Topic is required when there are two or more on the same day) | `press20250813_OTAs_ASBP.pdf`, `press20260522_EN.pdf` |
| Press clarification | `clarificationYYYYMMDD[_Topic].pdf` | `clarification20200625.pdf` |
| Press briefing transcript | `TranscriptYYYYMMDD[_Topic].pdf` | `Transcript20260212_Sugar.pdf` |
| KFTC decision | `KFTC<decision no>[_Nick].pdf` | `KFTC2023-093.pdf`, `KFTC2006-042_MS.pdf` |
| Court judgment or decision | `<case no>[_EN\|_Summary].pdf` (the romanised case number used by the court) | `2020Du36892.pdf`, `2020Du36892_EN.pdf`, `2021Hun-Ma619.pdf` |
| Statute, guideline or notification | `<ShortName><year>.pdf` | `UTPsGuidelines2024.pdf` (legacy: `KFTC_Sustainability_Guidelines_2024.pdf`) |
| Report or official document | `<Issuer>_<Topic>_<YYYYMMDD or YYYY>.pdf` | `KFTC_StatisticalYearbook_2025.pdf` (illustrative) |
| Sangyun Lee presentation | `<Topic>[_Venue]_YYYYMMDD.pdf` | `AED-ASBP_20260702.pdf`, `ASBP_Rikkyo_20221102.pdf`, `AED-ASBP_Glasgow_20261127.pdf` |
| Paper (own or by others) | `<Surname>_<year>[_Topic].pdf` | `Lee_2026.pdf` (legacy: `Kwon_MDDIA_2018.pdf`) |

## Collisions and order

- Press releases, clarifications and transcripts carry the **release date**: the date on which reporting is first permitted (보도시점), or the distribution date where there is no embargo. Do not use the newspaper date (e.g. "조간" of the following day).
- If the name is already taken, add `_Topic` or `_v2` to the **new** file only. Never rename the existing file.
- Judgments of courts other than the Supreme Court and the Constitutional Court may start with a court abbreviation, e.g. `SeoulHC_2021Nu36129.pdf`.
- Suffix order: `_Topic` first, then `_EN` / `_KR` / `_Summary` (e.g. `press20260522_AI_EN.pdf`).

Some existing files (for example `KFTC2006-042(MS).pdf`, `Press20250915.pdf`, `Kwon_MDDIA_2018.pdf`) predate these rules and keep their names.
