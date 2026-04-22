# Curriculum Visualizer Specification

This document is the source of truth for the project.

Every task that changes parser behavior, JSON structure, validation rules, layout rules, rendering behavior, or workflow assumptions must update this file before the task is considered complete.

## 1. Project Goal

Convert a university curriculum workbook into a normalized JSON model and render that JSON into a semester-by-semester prerequisite diagram.

Primary pipeline:

`XLSX / CSV source -> parser -> curriculum.vi.json + curriculum.en.json + validation-report.json -> Python diagram renderer -> export artifacts`

## 2. Source Files

### 2.1 Preferred source

- Workbook: `CTDT_Rangbuoc.xlsx`
- Expected sheet: `v9`

### 2.2 Fallback source

- CSV export: `cirriculum_raw.csv`

The parser must support the workbook as the canonical source and may use the CSV export for local development, debugging, fixtures, or skill-driven extraction.

## 3. Source Data Model

The source sheet contains a mix of title rows, sub-headers, category rows, module rows, separator rows, and course rows.

### 3.1 Logical columns

| Col | Header | Meaning |
| --- | --- | --- |
| A | `TT` | Display row number, may be formula-derived |
| B | `MaHP` | Course code, primary key candidate |
| C | unlabeled | Course name, usually Vietnamese plus English |
| D | `KHOILUONG` | Credit string in `C(L-T-P-S)` format |
| E-L | `KYHOC 1..8` | Semester markers, `x` means course belongs to semester |
| M | `MaHPTienQuyet` | Prerequisite dependency |
| N | `MaHPHocTruoc` | Prior-study dependency |
| O | `MaHPSongHanh` | Co-requisite dependency |
| P | overflow | Optional richer dependency expression |

### 3.2 Course code format

Course code regex:

```text
^[A-Z]{2,5}\d+$
```

Examples:
- `IT3180`
- `SSH1111`
- `FL1803`

## 4. Row Classification Rules

Every row must be classified into exactly one logical type.

### 4.1 Title / sub-header rows

Examples:
- document title row
- header row with field names
- semester number sub-header row

Behavior:
- discard from normalized course output
- may contribute metadata if relevant

### 4.2 Separator rows

Rows with no meaningful content.

Behavior:
- discard

### 4.3 Category header — form A

Detection:
- columns A and B empty
- column C contains text
- column D contains an integer credit total

Example meaning:
- category blocks like political theory, language, major core, orientation electives

### 4.4 Category header — form B

Detection:
- column B empty
- column D numeric
- either column A or C contains text

This is used for category headings where the label appears in column A instead of C.

### 4.5 Module header

Detection:
- column A contains a single string starting with `Module`

Examples:
- `Module 1- AI and Big Data`
- `Module 2- AI and IoT`

Modules belong to the enclosing orientation-elective category.

### 4.6 Course row

Detection:
- column A is integer-like or a formula-rendered display value
- column B matches the course code regex

Only course rows produce `Course` records.

## 5. Credits Format

The source credit string uses this format:

```text
C(L-T-P-S)
```

Meaning:
- `C`: total credits
- `L`: lecture hours
- `T`: tutorial hours
- `P`: practice/lab hours
- `S`: self-study hours

Required parse regex:

```text
^(\d+)\((\d+)-(\d+)-(\d+)-(\d+)\)$
```

The parser must:
- preserve the raw string
- parse structured numeric fields when valid
- emit a warning, not a fatal error, when malformed

## 6. Course Name Parsing

Column C commonly stores Vietnamese and English names.

### 6.1 Preferred split rule

Split on embedded newline first.

Expected shape:
- first line: Vietnamese name
- second line: English name, often wrapped in parentheses

### 6.2 Fallback split rule

If newline split fails, try this shape:

```text
^(.+?)\s*\((.+)\)\s*$
```

Use the trailing parenthetical as English when it appears to be English text, typically:
- no Vietnamese diacritics
- at least 2 words

### 6.3 Output fields

Each course must expose:
- `nameVi`
- `nameEn` or `null`

## 7. Semester Detection

Semesters are derived from columns E-L.

Rule:
- scan E through L
- treat case-insensitive `x` as selected
- map E to semester 1, F to 2, ..., L to 8

Output:
- `semesters: number[]`

Notes:
- most courses have one semester
- some electives may list multiple semesters

## 8. Dependency Grammar

Dependencies come from columns M, N, O, and sometimes P.

### 8.1 Dependency meanings

| Source column | Output field | Meaning |
| --- | --- | --- |
| M | `prerequisites` | must have passed |
| N | `prior` | must have studied before |
| O | `corequisites` | must be taken concurrently |
| P | overflow | richer alternative expression, preferred over O when populated and richer |

### 8.2 Supported tokens

- empty or `None` -> no dependency
- single code: `IT3011`
- `A; B` -> AND
- `A, B` -> AND
- `A|B` -> OR
- `A/B` -> OR
- parentheses for grouping
- optional trailing `=` must be stripped

### 8.3 Grammar

```ebnf
expr      := and_expr
and_expr  := or_expr ( (";" | ",") or_expr )*
or_expr   := atom ( ("|" | "/") atom )*
atom      := CODE | "(" expr ")"
CODE      := /[A-Z]{2,5}\d+/
```

### 8.4 Output AST

Dependencies must be normalized into this AST shape:

```json
{ "op": "ATOM", "code": "IT3011" }
```

```json
{ "op": "AND", "items": [ ... ] }
```

```json
{ "op": "OR", "items": [ ... ] }
```

### 8.5 Overflow precedence

If column P is populated and carries a richer expression than O, prefer P for the dependency parse.

## 9. Known Source-Specific Cases

### 9.1 Shared elective duplicates across modules

These known courses appear in both orientation modules and must be merged into one course with multiple module memberships:

- `IT4409`
- `IT3190`
- `IT4654`
- `IT4443`
- `IT4930`

### 9.2 Bachelor Thesis complex dependency

The thesis row contains a nested AND/OR expression and is a required regression case.

Observed expression:

```text
IT3940,(IT3190/IT4490),IT4409,(IT4441/IT4210),IT4991=
```

This must normalize into an AND expression with nested OR items.

### 9.3 Grenoble INP supplementary block

Treat the supplementary Grenoble INP section as its own category and include it in normalized output.

## 10. Normalized JSON Specification

Primary output files are written to `output/json_files/` with one file per curriculum and language:
- `curriculum_name_vi.json`
- `curriculum_name_en.json`

Validation output file:
- `curriculum_name_validation-report.json`

Rendered diagrams are written to `output/pdf_files/` using matching names:
- `curriculum_name_vi.pdf`
- `curriculum_name_en.pdf`

### 10.1 Root shape

Each curriculum JSON file must contain exactly one language. The renderer must consume a single-language curriculum structure and must not handle bilingual display within one diagram. Diagram titles must render only the localized `meta.title` for the selected language.

```json
{
  "meta": {
    "title": "KHUNG CHƯƠNG TRÌNH CỬ NHÂN CNTT VIỆT PHÁP (4 NĂM)",
    "totalSemesters": 8,
    "language": "vi"
  },
  "categories": [],
  "modules": [],
  "courses": []
}
```

### 10.2 Type reference

```ts
type Curriculum = {
  meta: {
    title: string;
    totalSemesters: number;
    language: "vi" | "en";
  };
  categories: Category[];
  modules: Module[];
  courses: Course[];
};

type Category = {
  id: string;
  name: string;
  totalCredits: number;
  color: string;
  courseCodes: string[];
};

type Module = {
  id: string;
  name: string;
  categoryId: string;
  courseCodes: string[];
};

type Course = {
  code: string;
  name: string;
  credits: {
    total: number;
    lecture: number;
    tutorial: number;
    practice: number;
    selfStudy: number;
    raw: string;
  };
  semesters: number[];
  categoryId: string;
  moduleIds: string[];
  prerequisites: DepExpr | null;
  prior: DepExpr | null;
  corequisites: DepExpr | null;
};

type DepExpr =
  | { op: "AND"; items: DepExpr[] }
  | { op: "OR"; items: DepExpr[] }
  | { op: "ATOM"; code: string };
```

## 11. Category Specification

### 11.1 Requirements

Categories must:
- preserve source order
- have deterministic IDs
- include total credits from the source header
- include a color string for rendering
- record the set of course codes assigned to the category
- expose exactly one localized `name` in each emitted JSON file

### 11.2 Category ID rules

Use stable slug-style IDs.

Examples:
- `major-core`
- `political-theory`
- `orientation-electives`
- `grenoble-inp-transfer-electives`

## 12. Module Specification

Modules exist only where the source declares module sub-groups.

Requirements:
- preserve source order
- belong to exactly one parent category
- record all associated course codes
- allow a course to appear in more than one module
- render with distinct background patterns in the diagram
- render shared-module courses with a combined grid pattern

## 13. Course Specification

### 13.1 Required invariants

- `code` is unique in final normalized output
- courses are deduplicated by code
- `moduleIds` is the union of all modules where the course appears
- `categoryId` must be resolved
- `semesters` must be 1-indexed integers
- dependencies must be AST or `null`
- each emitted curriculum JSON file must expose exactly one localized `name` per course

### 13.2 Deduplication rules

When the same code appears multiple times:
- merge into one `Course`
- union all `moduleIds`
- verify that remaining fields agree
- if fields conflict, keep parsing and record the conflict in validation output

## 14. Validation Report Specification

`validation-report.json` must record all parser warnings and non-fatal issues.

Minimum sections:
- skipped rows
- malformed cells
- unresolved dependency codes
- merged-course conflicts

Suggested shape:

```json
{
  "skippedRows": [],
  "malformedCells": [],
  "unresolvedDependencyCodes": [],
  "mergeConflicts": []
}
```

### 14.1 Skipped rows

Record rows that were ignored due to being:
- title rows
- sub-header rows
- separators
- malformed or unclassified rows

### 14.2 Malformed cells

Examples:
- invalid credit strings
- broken name structure
- invalid dependency expressions

### 14.3 Unresolved dependency codes

If a dependency references a code never declared as a course:
- do not fail
- record it in validation
- omit the invalid edge from final diagram edge generation

### 14.4 Merge conflicts

If duplicate course rows disagree on non-module fields, record:
- course code
- conflicting field(s)
- source row references if available

## 15. Edge Generation Specification

The diagram renderer must derive edges from dependency ASTs.

For each course and each dependency type:
- flatten the AST into atomic source course references
- preserve OR-group membership
- emit logical edges to the target course

### 15.1 Edge fields

Suggested internal edge shape:

```ts
type Edge = {
  from: string;
  to: string;
  type: "required" | "before" | "concurrent";
  orGroupId?: string;
};
```

### 15.2 Edge style mapping

| Dependency type | Source field | Visual style |
| --- | --- | --- |
| `required` | `prerequisites` | solid |
| `before` | `prior` | dashed |
| `concurrent` | `corequisites` | dotted |
| `OR` branch | any nested OR | orange branch bundle with shared arrow target |

## 16. Diagram Specification

The output diagram is a map-like academic flow layout organized by semester.

### 16.1 Core layout

- render 8 semesters as vertical columns
- label columns `Semester 1` through `Semester 8`
- place each course in the column for its earliest semester
- stack cards vertically within a semester
- preserve source category ordering inside columns
- maintain visible horizontal gaps between semester columns and between cards
- avoid card overlap for the full rendered dataset

### 16.1.1 Text fitting and fonts

- keep visible top margin above the diagram title and a clearly separated gap between the title block and the semester layout block
- course text must wrap within the card bounds rather than overflow outside the card
- card width and height may expand to fit inner text when needed, including enough vertical line spacing for the configured font size
- the renderer must prefer a Unicode-capable sans-serif font family so Vietnamese text renders correctly when glyphs are available in the environment
- rendered diagram text should use a 1.5x larger font scale than the previous baseline sizing

### 16.2 Course card contents

Each course card must display:
- course code prominently
- Vietnamese name
- English name if present
- raw credit string

### 16.3 Category styling

- category color is the primary grouping signal
- border, accent, header, or label may use the category color
- legend must display category name, color, credit total, and course count
- legend labels should use the available legend panel width rather than wrapping prematurely into a narrower text column
- the legend panel should stay compact, using roughly half of the previous legend width baseline

### 16.4 Module styling

Courses with `moduleIds.length > 1` must be visually marked as shared across modules.

This corresponds to the “in-both-modules” concept.

For the `Tự chọn theo định hướng` category:
- Module 1 courses use a low-opacity vertical-line background pattern
- Module 2 courses use a low-opacity horizontal-line background pattern
- courses belonging to both modules use a low-opacity grid background pattern
- the legend must include these module pattern annotations

### 16.5 Multi-semester course handling

If `semesters.length > 1`:
- render the course only once
- place it in the earliest semester
- show other semesters as badge or metadata on the card

### 16.6 Dependency styling

- prerequisites: solid lines
- prior-study edges: dashed lines
- co-requisites: dotted lines
- OR branches: orange-highlighted grouped branches
- all edges are directional toward the dependent course

### 16.7 Selection / optional / path annotations

The diagram must support visual annotations for elective structure and requirement path semantics.

The current design intent is:
- optional/selective groups may use dotted background treatment
- vertical path markers may indicate one dimension of grouped choice
- horizontal path markers may indicate another grouped choice dimension
- if a requirement spans two submodule dimensions, both vertical and horizontal markers may be used
- orientation elective modules may use low-opacity vertical, horizontal, and grid background patterns to distinguish module membership and overlap

These visual semantics must remain documented here whenever implemented or changed.

### 16.8 Interactivity requirements

When interactive rendering is enabled, the renderer or viewer should support:
- hover to highlight incoming and outgoing edges
- dim unrelated nodes and edges on focus
- click to open detail panel or metadata view
- pan and zoom across the full canvas
- keyboard focus order by semester then vertical card order

## 17. Export Specification

The project is implemented as a Python script, but the export artifact must remain suitable for sharing and printing.

Requirements:
- support A3 landscape export target
- keep course text selectable where feasible
- generated file should reopen correctly in standard PDF viewers

Reference dimensions from prior requirement analysis:
- A3 landscape
- approximately `1190 × 842 pt`

## 18. Python Implementation Constraints

- Python version: 3.14
- package manager: `uv`
- use project venv at `.venv`
- activate shell with `source .venv/bin/activate` before manual Python commands
- prefer `uv run ...` for project commands
- use typed Python throughout
- prefer standard library unless a project dependency is justified
- keep the app runnable as local scripts, not a web app

## 19. Repository Conventions

- source code: `src/curriculum_visualizer/`
- CLI entrypoints: `src/curriculum_visualizer/cli/`
- tests: `tests/`
- sample data: `data/`
- generated outputs: `output/`
- project rules: `AGENTS.md`
- persistent source of truth: `specification.md`

## 20. Required Commands

Preferred commands:

```bash
uv sync
source .venv/bin/activate
uv run pytest
uv run ruff check .
uv run pyright
```

After code changes:
- run lint
- run typecheck
- run tests if applicable
- update `specification.md` if behavior or assumptions changed

## 21. Acceptance Criteria

A task related to parser or diagram behavior is not complete unless all relevant criteria hold:

- workbook or CSV input can be parsed without manual editing
- all numbered course rows produce normalized course entries unless explicitly recorded as skipped
- shared elective duplicates merge correctly across modules
- unresolved dependency codes are reported, not fatal
- malformed credit cells are reported, not fatal
- thesis dependency expression remains correctly parsed
- diagram layout remains semester-column based
- category and dependency legend behavior remains consistent with this spec
- this file is updated if the task changes project behavior

## 22. Change Management Rules

### 22.1 This file is authoritative

If code, tests, skills, AGENTS instructions, or renderer behavior disagree with this file, update either:
- the implementation to match this file, or
- this file to match the intended new behavior

A task must not leave the project in a state where the implementation and this file silently diverge.

### 22.2 When to update this file

Update `specification.md` whenever a task changes:
- parser classification rules
- schema fields
- validation output shape
- dependency parsing semantics
- edge generation
- layout rules
- rendering behavior
- export behavior
- toolchain or workflow assumptions

### 22.3 What each update must include

Each spec update should:
- modify the relevant section directly
- avoid stale duplicate statements elsewhere in the file
- keep terminology consistent
- preserve this document as the single canonical reference
