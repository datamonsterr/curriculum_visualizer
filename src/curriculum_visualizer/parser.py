from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from openpyxl import load_workbook

from curriculum_visualizer.models import (
    Category,
    Course,
    Credits,
    Curriculum,
    DepExpr,
    Language,
    LocalizedCategory,
    LocalizedCourse,
    LocalizedCurriculum,
    LocalizedMeta,
    LocalizedModule,
    Meta,
    Module,
    ValidationReport,
)

COURSE_CODE_RE = re.compile(r"^[A-Z]{2,5}\d+[A-Z]?$")
CREDITS_RE = re.compile(r"^(\d+)\((\d+)-(\d+)-(\d+)-(\d+)\)$")
PAREN_NAME_RE = re.compile(r"^(.+?)\s*\((.+)\)\s*$")
SEMESTER_MARK_INDEXES = tuple(range(4, 12))
CATEGORY_COLORS = (
    "#4E79A7",
    "#F28E2B",
    "#E15759",
    "#76B7B2",
    "#59A14F",
    "#EDC948",
    "#B07AA1",
    "#FF9DA7",
    "#9C755F",
    "#BAB0AC",
)


class ParserWarning(Exception):
    pass


@dataclass(slots=True)
class ParsedCurriculum:
    curriculum: Curriculum
    validation_report: ValidationReport


@dataclass(slots=True)
class _RowContext:
    title_vi: str = ""
    current_category_id: str | None = None
    current_module_id: str | None = None


class _TokenStream:
    def __init__(self, tokens: Sequence[str]) -> None:
        self._tokens = list(tokens)
        self._index = 0

    def peek(self) -> str | None:
        if self._index >= len(self._tokens):
            return None
        return self._tokens[self._index]

    def pop(self) -> str:
        token = self.peek()
        if token is None:
            raise ValueError("Unexpected end of dependency expression")
        self._index += 1
        return token


class _Builder:
    def __init__(self) -> None:
        self.validation = ValidationReport()
        self.context = _RowContext()
        self.categories: list[Category] = []
        self.modules: list[Module] = []
        self.courses: list[Course] = []
        self._category_index: dict[str, Category] = {}
        self._module_index: dict[str, Module] = {}
        self._course_index: dict[str, Course] = {}
        self._color_index = 0

    def build(self) -> ParsedCurriculum:
        title_vi, title_en = _parse_title(self.context.title_vi)
        curriculum = Curriculum(
            meta=Meta(
                titleVi=title_vi or "KHUNG CHƯƠNG TRÌNH CỬ NHÂN CNTT VIỆT PHÁP (4 NĂM)",
                titleEn=title_en or "Bachelor of Vietnam France IT",
                totalSemesters=8,
            ),
            categories=self.categories,
            modules=self.modules,
            courses=self.courses,
        )
        self._record_unresolved_dependencies(curriculum)
        return ParsedCurriculum(curriculum=curriculum, validation_report=self.validation)

    def add_skipped_row(self, row_number: int, reason: str, row: Sequence[str]) -> None:
        self.validation.skippedRows.append(
            {"row": row_number, "reason": reason, "values": list(row[:16])}
        )

    def add_malformed_cell(self, row_number: int, field: str, value: str, message: str) -> None:
        self.validation.malformedCells.append(
            {"row": row_number, "field": field, "value": value, "message": message}
        )

    def ensure_category(self, name: str, total_credits: int) -> str:
        name_vi, name_en = _parse_bilingual_label(name)
        category_id = _slugify(name_vi or name)
        candidate = category_id
        suffix = 2
        while (
            candidate in self._category_index
            and self._category_index[candidate].nameVi != (name_vi or name)
        ):
            candidate = f"{category_id}-{suffix}"
            suffix += 1
        category_id = candidate
        if category_id in self._category_index:
            category = self._category_index[category_id]
            category.totalCredits = total_credits
            if name_en and not category.nameEn:
                category.nameEn = name_en
            self.context.current_category_id = category_id
            self.context.current_module_id = None
            return category_id
        category = Category(
            id=category_id,
            nameVi=name_vi or name,
            nameEn=name_en,
            totalCredits=total_credits,
            color=CATEGORY_COLORS[self._color_index % len(CATEGORY_COLORS)],
        )
        self._color_index += 1
        self.categories.append(category)
        self._category_index[category.id] = category
        self.context.current_category_id = category.id
        self.context.current_module_id = None
        return category.id

    def ensure_module(self, name: str) -> str:
        if self.context.current_category_id is None:
            raise ParserWarning("Module declared before category")
        name_vi, name_en = _parse_bilingual_label(name)
        module_id = _slugify(name_vi or name)
        candidate = module_id
        suffix = 2
        while (
            candidate in self._module_index
            and self._module_index[candidate].nameVi != (name_vi or name)
        ):
            candidate = f"{module_id}-{suffix}"
            suffix += 1
        module_id = candidate
        if module_id not in self._module_index:
            module = Module(
                id=module_id,
                nameVi=name_vi or name,
                nameEn=name_en,
                categoryId=self.context.current_category_id,
            )
            self.modules.append(module)
            self._module_index[module.id] = module
        else:
            module = self._module_index[module_id]
            if name_en and not module.nameEn:
                module.nameEn = name_en
        self.context.current_module_id = module_id
        return module_id

    def add_course(self, row_number: int, course: Course) -> None:
        existing = self._course_index.get(course.code)
        if existing is None:
            self.courses.append(course)
            self._course_index[course.code] = course
        else:
            self._merge_course(row_number, existing, course)
        category = self._category_index[course.categoryId]
        if course.code not in category.courseCodes:
            category.courseCodes.append(course.code)
        for module_id in course.moduleIds:
            module = self._module_index[module_id]
            if course.code not in module.courseCodes:
                module.courseCodes.append(course.code)

    def _merge_course(self, row_number: int, existing: Course, incoming: Course) -> None:
        fields = ("nameVi", "nameEn", "categoryId", "prerequisites", "prior", "corequisites")
        for field in fields:
            existing_value = getattr(existing, field)
            incoming_value = getattr(incoming, field)
            if existing_value != incoming_value and incoming_value not in (None, [], ""):
                self.validation.mergeConflicts.append(
                    {
                        "row": row_number,
                        "courseCode": existing.code,
                        "field": field,
                        "existing": existing_value,
                        "incoming": incoming_value,
                    }
                )
        if existing.credits != incoming.credits:
            self.validation.mergeConflicts.append(
                {
                    "row": row_number,
                    "courseCode": existing.code,
                    "field": "credits",
                    "existing": existing.credits.model_dump(),
                    "incoming": incoming.credits.model_dump(),
                }
            )
        existing.semesters = sorted(set(existing.semesters) | set(incoming.semesters))
        existing.moduleIds = sorted(set(existing.moduleIds) | set(incoming.moduleIds))

    def _record_unresolved_dependencies(self, curriculum: Curriculum) -> None:
        codes = {course.code for course in curriculum.courses}
        for course in curriculum.courses:
            for field in ("prerequisites", "prior", "corequisites"):
                expr = getattr(course, field)
                if expr is None:
                    continue
                for dep_code in _collect_dep_codes(expr):
                    if dep_code not in codes:
                        self.validation.unresolvedDependencyCodes.append(
                            {"courseCode": course.code, "field": field, "missingCode": dep_code}
                        )


def parse_curriculum_file(path: str | Path) -> Curriculum:
    return parse_curriculum_bundle(path).curriculum


def parse_curriculum_bundle(path: str | Path) -> ParsedCurriculum:
    source = Path(path)
    rows = _load_rows(source)
    builder = _Builder()
    for row_number, row in enumerate(rows, start=1):
        normalized = _normalize_row(row)
        _consume_row(builder, row_number, normalized)
    return builder.build()


def localize_curriculum(curriculum: Curriculum, language: Language) -> LocalizedCurriculum:
    categories = [
        LocalizedCategory(
            id=category.id,
            name=_select_text(category.nameVi, category.nameEn, language),
            totalCredits=category.totalCredits,
            color=category.color,
            courseCodes=list(category.courseCodes),
        )
        for category in curriculum.categories
    ]
    modules = [
        LocalizedModule(
            id=module.id,
            name=_select_text(module.nameVi, module.nameEn, language),
            categoryId=module.categoryId,
            courseCodes=list(module.courseCodes),
        )
        for module in curriculum.modules
    ]
    courses = [
        LocalizedCourse(
            code=course.code,
            name=_select_text(course.nameVi, course.nameEn, language),
            credits=course.credits.model_copy(deep=True),
            semesters=list(course.semesters),
            categoryId=course.categoryId,
            moduleIds=list(course.moduleIds),
            prerequisites=course.prerequisites,
            prior=course.prior,
            corequisites=course.corequisites,
        )
        for course in curriculum.courses
    ]
    meta = LocalizedMeta(
        title=_select_text(curriculum.meta.titleVi, curriculum.meta.titleEn, language),
        totalSemesters=curriculum.meta.totalSemesters,
        language=language,
    )
    return LocalizedCurriculum(
        meta=meta,
        categories=categories,
        modules=modules,
        courses=courses,
    )


def write_curriculum_outputs(
    parsed: ParsedCurriculum, output_dir: str | Path
) -> tuple[Path, Path, Path]:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    curriculum_vi_path = target_dir / "curriculum.vi.json"
    curriculum_en_path = target_dir / "curriculum.en.json"
    validation_path = target_dir / "validation-report.json"
    curriculum_vi_path.write_text(
        localize_curriculum(parsed.curriculum, Language.VI).model_dump_json(indent=2),
        encoding="utf-8",
    )
    curriculum_en_path.write_text(
        localize_curriculum(parsed.curriculum, Language.EN).model_dump_json(indent=2),
        encoding="utf-8",
    )
    validation_path.write_text(
        parsed.validation_report.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return curriculum_vi_path, curriculum_en_path, validation_path


def _select_text(primary: str, secondary: str | None, language: Language) -> str:
    if language is Language.EN:
        return secondary or primary
    return primary or secondary or ""


def _load_rows(path: Path) -> list[list[str]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _load_csv_rows(path)
    if suffix == ".xlsx":
        workbook = load_workbook(path, data_only=True)
        sheet_name = "v9" if "v9" in workbook.sheetnames else workbook.sheetnames[0]
        sheet = workbook[sheet_name]
        return [
            ["" if cell is None else str(cell) for cell in row]
            for row in sheet.iter_rows(values_only=True)
        ]
    raise ValueError(f"Unsupported curriculum source: {path}")


def _load_csv_rows(path: Path) -> list[list[str]]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1258", "cp1252", "latin-1"):
        try:
            text = _repair_mojibake(raw.decode(encoding))
            return [list(row) for row in csv.reader(text.splitlines())]
        except UnicodeDecodeError:
            continue
    text = _repair_mojibake(raw.decode("latin-1", errors="replace"))
    return [list(row) for row in csv.reader(text.splitlines())]


def _normalize_row(row: Sequence[str]) -> list[str]:
    values = list(row[:16])
    while len(values) < 16:
        values.append("")
    return [_clean_cell(value) for value in values]


def _consume_row(builder: _Builder, row_number: int, row: list[str]) -> None:
    primary_row = _realign_row(row)
    col_a, col_b, col_c, col_d = primary_row[0], primary_row[1], primary_row[2], primary_row[3]
    if row_number == 1:
        builder.context.title_vi = row[1] or col_a or col_c
        builder.add_skipped_row(row_number, "title", row)
        return
    if _is_header_row(row):
        builder.add_skipped_row(row_number, "header", row)
        return
    if _is_separator_row(row):
        builder.add_skipped_row(row_number, "separator", row)
        return
    if _is_module_row(col_a) or _is_module_row(col_b):
        module_name = col_a or col_b
        try:
            builder.ensure_module(module_name)
        except ParserWarning as error:
            builder.add_malformed_cell(row_number, "module", module_name, str(error))
        return
    category_name = _extract_category_name(primary_row)
    total_credits = _parse_integer(col_d)
    if category_name is not None and total_credits is not None:
        builder.ensure_category(category_name, total_credits)
        return
    if _is_course_row(col_a, col_b):
        course = _parse_course_row(builder, row_number, primary_row)
        if course is not None:
            builder.add_course(row_number, course)
        return
    builder.add_skipped_row(row_number, "unclassified", row)


def _is_header_row(row: Sequence[str]) -> bool:
    joined = " ".join(part.casefold() for part in row[:6] if part)
    semester_headers = [str(value) for value in range(1, 9)]
    return (
        "course id" in joined
        or "semester" in joined
        or "mã số" in joined
        or row[5:13] == semester_headers
        or row[4:12] == semester_headers
    )


def _is_separator_row(row: Sequence[str]) -> bool:
    return not any(part.strip() for part in row)


def _is_module_row(col_a: str) -> bool:
    return col_a.startswith("Module")


def _extract_category_name(row: Sequence[str]) -> str | None:
    col_a, col_b, col_c, col_d = row[0], row[1], row[2], row[3]
    if _parse_integer(col_d) is None:
        return None
    if not col_a and not col_b and col_c:
        return col_c
    if not col_b and col_a:
        return col_a
    if not col_c and col_b and not COURSE_CODE_RE.match(col_b):
        return col_b
    return None


def _realign_row(row: Sequence[str]) -> list[str]:
    has_shifted_course_layout = (
        len(row) >= 16
        and COURSE_CODE_RE.match(row[2])
        and (not row[1] or _looks_integer_like(row[1]))
    )
    if has_shifted_course_layout:
        aligned = [""] * 16
        aligned[0] = row[1]
        aligned[1] = row[2]
        aligned[2] = row[3]
        aligned[3] = row[4]
        aligned[4:12] = list(row[5:13])
        aligned[12] = row[13]
        aligned[13] = row[14]
        aligned[14] = ""
        aligned[15] = row[15]
        return aligned
    if len(row) >= 16 and row[1].startswith("Module"):
        aligned = [""] * 16
        aligned[0] = row[1]
        return aligned
    has_category_layout = (
        len(row) >= 16
        and _parse_integer(row[4]) is not None
        and row[1]
        and not row[2]
        and not row[3]
    )
    if has_category_layout:
        aligned = [""] * 16
        aligned[2] = row[1]
        aligned[3] = row[4]
        return aligned
    has_shifted_category_layout = (
        len(row) >= 16
        and _parse_integer(row[4]) is not None
        and row[1]
        and not COURSE_CODE_RE.match(row[1])
    )
    if has_shifted_category_layout:
        aligned = [""] * 16
        aligned[2] = row[1]
        aligned[3] = row[4]
        return aligned
    return list(row)


def _parse_integer(value: str) -> int | None:
    stripped = value.strip()
    if stripped.isdigit():
        return int(stripped)
    match = re.fullmatch(r"\((\d+)\)", stripped)
    if match is None:
        return None
    return int(match.group(1))


def _is_course_row(col_a: str, col_b: str) -> bool:
    if not COURSE_CODE_RE.match(col_b):
        return False
    if not col_a.strip():
        return True
    if _looks_integer_like(col_a):
        return True
    return bool(col_b.strip()) and _looks_integer_like(col_b)


def _looks_integer_like(value: str) -> bool:
    stripped = value.strip()
    return stripped.isdigit()


def _parse_course_row(builder: _Builder, row_number: int, row: Sequence[str]) -> Course | None:
    if builder.context.current_category_id is None:
        builder.add_malformed_cell(row_number, "category", "", "Course encountered before category")
        return None
    code = row[1]
    if not code:
        builder.add_skipped_row(row_number, "course-missing-code", row)
        return None
    name_vi, name_en = _parse_course_name(row[2])
    credits = _parse_credits(builder, row_number, row[3])
    semesters = [index - 3 for index in SEMESTER_MARK_INDEXES if _is_semester_marker(row[index])]
    coreq_source = _choose_corequisite_source(row[14], row[15])
    module_ids = [builder.context.current_module_id] if builder.context.current_module_id else []
    return Course(
        code=code,
        nameVi=name_vi,
        nameEn=name_en,
        credits=credits,
        semesters=semesters,
        categoryId=builder.context.current_category_id,
        moduleIds=module_ids,
        prerequisites=_parse_dependency(builder, row_number, "prerequisites", row[12]),
        prior=_parse_dependency(builder, row_number, "prior", row[13]),
        corequisites=_parse_dependency(builder, row_number, "corequisites", coreq_source),
    )


def _parse_title(value: str) -> tuple[str, str | None]:
    text = value.strip()
    lines = [part.strip() for part in text.splitlines() if part.strip()]
    if len(lines) >= 2 and _looks_english(lines[-1]):
        return " ".join(lines[:-1]), lines[-1]
    return text, None


def _parse_bilingual_label(value: str) -> tuple[str, str | None]:
    text = value.strip()
    override = _localized_label_overrides().get(text)
    if override is not None:
        return override
    lines = [part.strip() for part in text.splitlines() if part.strip()]
    if len(lines) >= 2 and _looks_english(lines[-1]):
        return " ".join(lines[:-1]), lines[-1]
    if " - " in text:
        left, right = (part.strip() for part in text.split(" - ", 1))
        if _looks_english(right):
            return left, right
    if "-" in text:
        left, right = (part.strip() for part in text.split("-", 1))
        if _looks_english(right):
            return left, right
    if ") (" in text:
        left, right = text.split(") (", 1)
        candidate_en = right.rstrip(") ").strip()
        if _looks_english(candidate_en):
            return f"{left})".strip(), candidate_en
    match = PAREN_NAME_RE.match(text)
    if match and _looks_english(match.group(2)):
        return match.group(1).strip(), match.group(2).strip()
    return text, None


def _parse_course_name(value: str) -> tuple[str, str | None]:
    text = value.strip()
    lines = [part.strip() for part in text.splitlines() if part.strip()]
    if len(lines) >= 2:
        return lines[0], _strip_wrapping_parentheses(" ".join(lines[1:]))
    match = PAREN_NAME_RE.match(text)
    if match and _looks_english(match.group(2)):
        return match.group(1).strip(), match.group(2).strip()
    return text, None


def _parse_credits(builder: _Builder, row_number: int, value: str) -> Credits:
    cleaned = value.replace(" ", "")
    match = CREDITS_RE.match(cleaned)
    if match is None:
        builder.add_malformed_cell(row_number, "credits", value, "Invalid credit string")
        return Credits(total=0, lecture=0, tutorial=0, practice=0, selfStudy=0, raw=value)
    total, lecture, tutorial, practice, self_study = (int(part) for part in match.groups())
    return Credits(
        total=total,
        lecture=lecture,
        tutorial=tutorial,
        practice=practice,
        selfStudy=self_study,
        raw=cleaned,
    )


def _choose_corequisite_source(coreq: str, overflow: str) -> str:
    coreq_clean = _normalize_dependency_text(coreq)
    overflow_clean = _normalize_dependency_text(overflow)
    if overflow_clean and len(overflow_clean) > len(coreq_clean):
        return overflow_clean
    return coreq_clean or overflow_clean


def _parse_dependency(
    builder: _Builder,
    row_number: int,
    field: str,
    value: str,
) -> DepExpr | None:
    normalized = _normalize_dependency_text(value)
    if not normalized:
        return None
    try:
        tokens = re.findall(r"[A-Z]{2,5}\d+|[(),;|/]", normalized)
        stream = _TokenStream(tokens)
        expr = _parse_and_expr(stream)
        if stream.peek() is not None:
            raise ValueError(f"Unexpected token {stream.peek()}")
        return expr
    except ValueError as error:
        builder.add_malformed_cell(row_number, field, value, str(error))
        return None


def _parse_and_expr(stream: _TokenStream) -> DepExpr:
    items = [_parse_or_expr(stream)]
    while stream.peek() in {",", ";"}:
        stream.pop()
        items.append(_parse_or_expr(stream))
    if len(items) == 1:
        return items[0]
    return {"op": "AND", "items": items}


def _parse_or_expr(stream: _TokenStream) -> DepExpr:
    items = [_parse_atom(stream)]
    while stream.peek() in {"|", "/"}:
        stream.pop()
        items.append(_parse_atom(stream))
    if len(items) == 1:
        return items[0]
    return {"op": "OR", "items": items}


def _parse_atom(stream: _TokenStream) -> DepExpr:
    token = stream.pop()
    if token == "(":
        expr = _parse_and_expr(stream)
        closing = stream.pop()
        if closing != ")":
            raise ValueError(f"Expected ')', got {closing}")
        return expr
    if COURSE_CODE_RE.match(token):
        return {"op": "ATOM", "code": token}
    raise ValueError(f"Unexpected token {token}")


def _normalize_dependency_text(value: str) -> str:
    text = value.strip().replace("None", "").replace(" ", "")
    return text.rstrip("=")


def _collect_dep_codes(expr: DepExpr) -> Iterable[str]:
    if expr["op"] == "ATOM":
        return [expr["code"]]
    codes: list[str] = []
    for item in expr["items"]:
        codes.extend(_collect_dep_codes(item))
    return codes


def _is_semester_marker(value: str) -> bool:
    stripped = value.strip().casefold()
    if not stripped:
        return False
    return stripped not in {"0", "none", "ok"}


def _clean_cell(value: object) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\ufeff", "").replace("\xa0", " ").replace("�", "").strip()
    compact = (
        re.sub(r"\s+", " ", text)
        if "\n" not in text
        else "\n".join(
            re.sub(r"\s+", " ", part).strip() for part in text.splitlines()
        ).strip()
    )
    return unicodedata.normalize("NFC", _repair_mojibake(compact))


@lru_cache(maxsize=1)
def _replacement_table() -> dict[str, str]:
    project_root = Path(__file__).resolve().parents[2]
    fixed_words_path = project_root / "fixed_words.json"
    if fixed_words_path.exists():
        return json.loads(fixed_words_path.read_text(encoding="utf-8"))
    return {}


@lru_cache(maxsize=1)
def _localized_label_overrides() -> dict[str, tuple[str, str]]:
    return {
        "Tiếng Anh HUST start - English": ("Tiếng Anh HUST start", "English"),
        "Kiến thức bổ trợ xã hội- Soft skills": (
            "Kiến thức bổ trợ xã hội",
            "Soft skills",
        ),
        "Tự chọn theo định hướng- Elective course": (
            "Tự chọn theo định hướng",
            "Elective course",
        ),
        (
            "Thực tập kỹ thuật và Đồ án tốt nghiệp Cử nhân "
            "-Engineering Internship and Bachelor Thesis"
        ): (
            "Thực tập kỹ thuật và Đồ án tốt nghiệp Cử nhân",
            "Engineering Internship and Bachelor Thesis",
        ),
        "Module 2- IoT thông minh Module 2- AIoT": (
            "Module 2- IoT thông minh",
            "Module 2- AIoT",
        ),
    }


def _repair_mojibake(text: str) -> str:
    repaired = text
    for wrong, correct in _replacement_table().items():
        repaired = repaired.replace(wrong, correct)
    return repaired


def _strip_wrapping_parentheses(value: str) -> str:
    stripped = value.strip()
    if stripped.startswith("(") and stripped.endswith(")"):
        return stripped[1:-1].strip()
    return stripped


def _looks_english(value: str) -> bool:
    normalized = unicodedata.normalize("NFD", value)
    has_no_diacritics = all(unicodedata.category(char) != "Mn" for char in normalized)
    return has_no_diacritics and len(value.split()) >= 2


def _slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    ascii_value = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_value).strip("-").lower()
    return slug or "unnamed"
