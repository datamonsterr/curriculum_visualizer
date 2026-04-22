---
name: xlsx-to-curriculum-json
description: Convert a curriculum XLSX workbook into the normalized curriculum JSON schema and validation report used by this project
compatibility: opencode
metadata:
  audience: project
  workflow: curriculum-parser
---
## Use when
- The user wants to ingest or normalize a curriculum workbook.
- The task involves converting `.xlsx` or exported `.csv` data into this project's JSON schema.
- The agent needs to interpret category rows, module rows, course rows, or dependency expressions.

## Do not use when
- The task is only diagram styling or rendering after JSON already exists.
- The task is unrelated to curriculum source ingestion.
- The task needs human review of business decisions instead of parser execution.

## Inputs
- Preferred source: workbook sheet `v9` from `CTDT_Rangbuoc.xlsx`.
- Fallback source: `cirriculum_raw.csv` when workbook is unavailable.
- Target outputs:
  - `curriculum.json`
  - `validation-report.json`

## Required schema
Produce:
- `meta`
- `categories`
- `modules`
- `courses`

Each course must include:
- `code`
- `nameVi`
- `nameEn`
- `credits` with `total`, `lecture`, `tutorial`, `practice`, `selfStudy`, `raw`
- `semesters`
- `categoryId`
- `moduleIds`
- `prerequisites`
- `prior`
- `corequisites`

Dependency expressions must use:
- `{ "op": "AND", "items": [...] }`
- `{ "op": "OR", "items": [...] }`
- `{ "op": "ATOM", "code": "IT3180" }`

## Row classification rules
Classify rows as one of:
- title or sub-header rows -> discard
- separator rows -> discard
- category header form A: columns A and B empty, column C has text, column D is integer credit total
- category header form B: B empty, D numeric, and A or C has text
- module header: column A starts with `Module`
- course row: column A integer or formula-like display value and column B matches `^[A-Z]{2,5}\d+$`

## Parsing rules
1. Parse credits with `^(\d+)\((\d+)-(\d+)-(\d+)-(\d+)\)$`.
2. Derive semesters from columns E-L where value is `x` case-insensitively.
3. Parse dependency strings from M, N, O and prefer P over O when P is present and richer.
4. Accept `;` and `,` as AND separators, `/` and `|` as OR separators.
5. Strip whitespace aggressively and remove trailing `=` from dependency expressions.
6. Split course names using newline first; otherwise detect trailing English parenthetical text heuristically.
7. Deduplicate courses by `code`; merge `moduleIds` and warn on field conflicts.
8. Record skipped rows, malformed cells, unresolved codes, and merge conflicts in `validation-report.json`.

## Known project-specific facts
- Shared dual-module electives include `IT4409`, `IT3190`, `IT4654`, `IT4443`, and `IT4930`.
- Multi-semester courses should render once in the earliest semester.
- The Grenoble INP supplementary block should be included as its own category.
- The Bachelor Thesis row contains the richest nested dependency expression and is a key regression case.

## Execution guidance
- Prefer `openpyxl` for XLSX parsing in Python.
- Keep parser warnings non-fatal.
- Preserve source ordering for categories and stable ordering for courses.
- Validate that every referenced dependency code either resolves or is reported unresolved.
