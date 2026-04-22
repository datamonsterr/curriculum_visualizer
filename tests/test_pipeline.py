from __future__ import annotations

from pathlib import Path

from curriculum_visualizer.cli.main import (
    _artifact_stem,
    render_all_json_diagrams,
    write_localized_outputs,
)
from curriculum_visualizer.models import Language
from curriculum_visualizer.parser import localize_curriculum, parse_curriculum_bundle

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_XLSX = PROJECT_ROOT / "input" / "curiculum_global_ict_raw.xlsx"


def test_parse_curriculum_bundle_from_xlsx() -> None:
    parsed = parse_curriculum_bundle(SAMPLE_XLSX)

    assert parsed.curriculum.meta.totalSemesters == 8
    assert len(parsed.curriculum.categories) >= 8
    assert len(parsed.curriculum.courses) >= 70

    thesis = next(course for course in parsed.curriculum.courses if course.code == "IT4125E")
    assert thesis.corequisites is not None
    assert thesis.corequisites["op"] == "AND"

    shared = next(course for course in parsed.curriculum.courses if course.code == "IT4409E")
    assert len(shared.moduleIds) == 2

    assert parsed.validation_report.skippedRows


def test_write_outputs_and_render_diagram(tmp_path: Path) -> None:
    json_dir = tmp_path / "json_files"
    pdf_dir = tmp_path / "pdf_files"

    json_paths = write_localized_outputs(SAMPLE_XLSX, json_dir)
    pdf_paths = render_all_json_diagrams(json_dir, pdf_dir)

    assert len(json_paths) == 3
    assert all(path.exists() for path in json_paths)
    assert (json_dir / "curiculum_global_ict_raw_vi.json").exists()
    assert (json_dir / "curiculum_global_ict_raw_en.json").exists()
    assert (json_dir / "curiculum_global_ict_raw_validation-report.json").exists()
    assert (pdf_dir / "curiculum_global_ict_raw_vi.pdf").exists()
    assert (pdf_dir / "curiculum_global_ict_raw_en.pdf").exists()
    assert len(pdf_paths) == 2
    assert all(path.stat().st_size > 0 for path in pdf_paths)


def test_artifact_stem_uses_input_basename() -> None:
    assert _artifact_stem(Path("data/2026 curriculum.xlsx")) == "2026-curriculum"


def test_localize_curriculum_uses_single_language_fields() -> None:
    parsed = parse_curriculum_bundle(SAMPLE_XLSX)

    localized_vi = localize_curriculum(parsed.curriculum, Language.VI)
    localized_en = localize_curriculum(parsed.curriculum, Language.EN)

    assert localized_vi.meta.language is Language.VI
    assert localized_en.meta.language is Language.EN
    assert localized_vi.meta.title == parsed.curriculum.meta.titleVi
    assert localized_en.meta.title == parsed.curriculum.meta.titleEn
    assert localized_vi.categories[0].name == parsed.curriculum.categories[0].nameVi
    assert localized_en.categories[0].name == (
        parsed.curriculum.categories[0].nameEn or parsed.curriculum.categories[0].nameVi
    )
    assert localized_vi.modules[0].name == parsed.curriculum.modules[0].nameVi
    assert localized_en.modules[0].name == (
        parsed.curriculum.modules[0].nameEn or parsed.curriculum.modules[0].nameVi
    )
    assert not hasattr(localized_vi.courses[0], "nameVi")
    assert not hasattr(localized_en.categories[0], "nameEn")
    assert all(course.name for course in localized_vi.courses)
    assert all(course.name for course in localized_en.courses)
