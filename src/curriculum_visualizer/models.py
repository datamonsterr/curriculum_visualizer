from __future__ import annotations

from enum import StrEnum
from typing import Literal, TypedDict

from pydantic import BaseModel, Field


class DepAtom(TypedDict):
    op: Literal["ATOM"]
    code: str


class DepGroup(TypedDict):
    op: Literal["AND", "OR"]
    items: list[DepExpr]


DepExpr = DepAtom | DepGroup


class Language(StrEnum):
    VI = "vi"
    EN = "en"


class Credits(BaseModel):
    total: int
    lecture: int
    tutorial: int
    practice: int
    selfStudy: int
    raw: str


class Category(BaseModel):
    id: str
    nameVi: str
    nameEn: str | None = None
    totalCredits: int
    color: str
    courseCodes: list[str] = Field(default_factory=list)


class Module(BaseModel):
    id: str
    nameVi: str
    nameEn: str | None = None
    categoryId: str
    courseCodes: list[str] = Field(default_factory=list)


class Course(BaseModel):
    code: str
    nameVi: str
    nameEn: str | None = None
    credits: Credits
    semesters: list[int] = Field(default_factory=list)
    categoryId: str
    moduleIds: list[str] = Field(default_factory=list)
    prerequisites: DepExpr | None = None
    prior: DepExpr | None = None
    corequisites: DepExpr | None = None


class Meta(BaseModel):
    titleVi: str
    titleEn: str
    totalSemesters: int = 8


class Curriculum(BaseModel):
    meta: Meta
    categories: list[Category] = Field(default_factory=list)
    modules: list[Module] = Field(default_factory=list)
    courses: list[Course] = Field(default_factory=list)


class LocalizedMeta(BaseModel):
    title: str
    totalSemesters: int = 8
    language: Language


class LocalizedCategory(BaseModel):
    id: str
    name: str
    totalCredits: int
    color: str
    courseCodes: list[str] = Field(default_factory=list)


class LocalizedModule(BaseModel):
    id: str
    name: str
    categoryId: str
    courseCodes: list[str] = Field(default_factory=list)


class LocalizedCourse(BaseModel):
    code: str
    name: str
    credits: Credits
    semesters: list[int] = Field(default_factory=list)
    categoryId: str
    moduleIds: list[str] = Field(default_factory=list)
    prerequisites: DepExpr | None = None
    prior: DepExpr | None = None
    corequisites: DepExpr | None = None


class LocalizedCurriculum(BaseModel):
    meta: LocalizedMeta
    categories: list[LocalizedCategory] = Field(default_factory=list)
    modules: list[LocalizedModule] = Field(default_factory=list)
    courses: list[LocalizedCourse] = Field(default_factory=list)


class ValidationReport(BaseModel):
    skippedRows: list[dict[str, object]] = Field(default_factory=list)
    malformedCells: list[dict[str, object]] = Field(default_factory=list)
    unresolvedDependencyCodes: list[dict[str, object]] = Field(default_factory=list)
    mergeConflicts: list[dict[str, object]] = Field(default_factory=list)
