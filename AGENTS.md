# Curriculum Visualizer

## Project purpose
- This project converts a curriculum workbook into a normalized JSON model and renders a semester-by-semester prerequisite diagram.
- Primary pipeline: XLSX workbook -> parser -> `curriculum.json` + `validation-report.json` -> Python-rendered diagram.
- Current raw sample source: `cirriculum_raw.csv`.

## Stack
- Python 3.14 managed with `uv`.
- Prefer standard library where reasonable.
- Use typed Python throughout.
- Keep the app runnable as a local script, not a web app.

## Repository conventions
- Put source code under `src/curriculum_visualizer/`.
- Put CLI entrypoints or runnable scripts under `src/curriculum_visualizer/cli/` or project root only if necessary.
- Put generated outputs under `output/`.
- Keep sample input data under `data/`.
- Keep tests under `tests/` mirroring `src/`.

## Parser conventions
- Follow the requirement analysis exactly for row classification, dependency parsing, course deduplication, and validation reporting.
- Treat malformed rows and unresolved dependency codes as warnings, not fatal errors.
- Preserve source order for categories and deterministic ordering for rendered output.
- Keep raw credit strings and parsed credit components.
- Prefer explicit AST structures over ad-hoc strings after parsing.

## Diagram conventions
- Render 8 semesters as vertical columns.
- Place each course once, in the earliest semester if multiple semesters are listed.
- Use category color as the primary visual grouping signal.
- Encode dependency types with distinct line styles.
- Keep text selectable in exports when feasible.

## Coding rules
- Use dataclasses or pydantic-like typed structures only if already adopted; otherwise prefer stdlib `dataclasses` and `TypedDict`.
- Keep functions small and deterministic.
- Avoid hidden global state.
- Do not add comments unless asked.
- Do not silently swallow parse errors; record them in validation output.

## Tooling
- Preferred package manager: `uv`.
- Always use the project virtual environment at `.venv`.
- Before running Python tooling manually in a shell, activate the environment first with `source .venv/bin/activate`.
- When possible, prefer `uv run ...` so commands execute inside the project environment.
- Preferred commands:
  - `uv sync`
  - `source .venv/bin/activate`
  - `uv run pytest`
  - `uv run ruff check .`
  - `uv run pyright`
- Run lint and typecheck after making changes.

## Documentation rules
- `specification.md` is the project source of truth for source formats, normalized JSON, validation behavior, and diagram rules.
- Any task that changes behavior or assumptions must update `specification.md` before completion.

## OpenCode rules
- Use `context7` when library or framework docs are needed.
- Use the local `xlsx-to-curriculum-json` skill when the task is workbook-to-JSON conversion.
- Prefer project-local `.opencode/` and `.agents/` assets over global ones.
