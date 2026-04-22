from __future__ import annotations

import argparse
import re
from pathlib import Path

from pydantic import BaseModel

from curriculum_visualizer.diagram import render_curriculum_diagram
from curriculum_visualizer.models import Language, LocalizedCurriculum
from curriculum_visualizer.parser import localize_curriculum, parse_curriculum_bundle


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="curriculum-visualizer")
    parser.add_argument("inputs", nargs="*", default=["cirriculum_raw.csv"])
    parser.add_argument("--output-dir", default="output")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    project_root = Path(__file__).resolve().parents[3]
    output_root = (project_root / args.output_dir).resolve()
    json_dir = output_root / "json_files"
    pdf_dir = output_root / "pdf_files"
    for raw_input in args.inputs:
        input_path = (project_root / raw_input).resolve()
        json_paths = write_localized_outputs(input_path, json_dir)
        print(f"input={input_path}")
        for json_path in json_paths:
            print(f"json={json_path}")
    for pdf_path in render_all_json_diagrams(json_dir, pdf_dir):
        print(f"pdf={pdf_path}")
    return 0


def write_localized_outputs(input_path: Path, json_dir: Path) -> list[Path]:
    parsed = parse_curriculum_bundle(input_path)
    json_dir.mkdir(parents=True, exist_ok=True)
    stem = _artifact_stem(input_path)
    paths = [
        _write_json(
            json_dir / f"{stem}_{Language.VI.value}.json",
            localize_curriculum(parsed.curriculum, Language.VI),
        ),
        _write_json(
            json_dir / f"{stem}_{Language.EN.value}.json",
            localize_curriculum(parsed.curriculum, Language.EN),
        ),
        _write_json(
            json_dir / f"{stem}_validation-report.json",
            parsed.validation_report,
        ),
    ]
    return paths


def render_all_json_diagrams(json_dir: Path, pdf_dir: Path) -> list[Path]:
    if not json_dir.exists():
        return []
    pdf_dir.mkdir(parents=True, exist_ok=True)
    rendered_paths: list[Path] = []
    for json_path in sorted(json_dir.glob("*.json")):
        if json_path.name.endswith("_validation-report.json"):
            continue
        curriculum = LocalizedCurriculum.model_validate_json(json_path.read_text(encoding="utf-8"))
        rendered_paths.append(
            render_curriculum_diagram(curriculum, pdf_dir / f"{json_path.stem}.pdf")
        )
    return rendered_paths


def _write_json(path: Path, payload: BaseModel) -> Path:
    path.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
    return path


def _artifact_stem(input_path: Path) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", input_path.stem).strip("-._")
    return slug or "curriculum"


if __name__ == "__main__":
    raise SystemExit(main())
