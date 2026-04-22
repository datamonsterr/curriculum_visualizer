from __future__ import annotations

import textwrap
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch, Rectangle

from curriculum_visualizer.models import (
    DepExpr,
    LocalizedCourse,
    LocalizedCurriculum,
    LocalizedModule,
)

FONT_SCALE = 2.8125
CARD_WIDTH = 1.55
BASE_COLUMN_GAP = CARD_WIDTH * 2
MIN_CARD_HEIGHT = 0.0
CARD_GAP = 0.24
TITLE_FONT_SCALE = 3.0
TITLE_HEIGHT = 1.45
LEGEND_OVERLAY_OFFSET = 0.18
HEADER_HEIGHT = 0.65
LEFT_MARGIN = 0.18
TOP_MARGIN = 0.45
BOTTOM_MARGIN = 0.16
TEXT_WRAP_WIDTH = 20
LEGEND_COMPACT_WIDTH = CARD_WIDTH * 4.6
RIGHT_MARGIN = 0.12
INNER_PADDING = 0.08
CARD_TEXT_PADDING_X = 0.05
CARD_TEXT_PADDING_Y = 0.11
CARD_LINE_HEIGHT = 0.36
LEGEND_ITEM_HEIGHT = 0.58
LEGEND_PANEL_PADDING = 0.06
MODULE_PATTERN_ALPHA = 0.16
MODULE_PATTERN_LINEWIDTH = 1.15
MODULE_PATTERN_SPACING = 0.18
HEADER_FONT_SIZE = 11 * FONT_SCALE
CARD_FONT_SIZE = 7.1 * FONT_SCALE
LEGEND_FONT_SIZE = 6.2 * FONT_SCALE
TITLE_FONT_SIZE = CARD_FONT_SIZE * TITLE_FONT_SCALE
LINE_STYLES = {
    "required": ("#1D4ED8", "solid"),
    "before": ("#7C3AED", (0, (6, 4))),
    "concurrent": ("#059669", (0, (1, 3))),
}
OR_COLOR = "#F28E2B"
MODULE_HATCHES = {
    "module-1": "|",
    "module-2": "-",
}


@dataclass(slots=True)
class _Edge:
    source: str
    target: str
    edge_type: str
    or_group_id: str | None = None


@dataclass(slots=True)
class _PlacedCourse:
    course: LocalizedCourse
    x: float
    y: float
    width: float
    height: float
    lines: list[str]


def _card_width(curriculum: LocalizedCurriculum) -> float:
    max_line_length = max(
        (
            len(line)
            for course in curriculum.courses
            for line in _build_card_lines(course)
        ),
        default=TEXT_WRAP_WIDTH,
    )
    return max(CARD_WIDTH, CARD_TEXT_PADDING_X * 2 + max_line_length * 0.145)


def _legend_width(card_width: float) -> float:
    return card_width * 2.3


def _total_width(card_width: float) -> float:
    return (
        LEFT_MARGIN
        + 8 * card_width
        + 7 * BASE_COLUMN_GAP
        + INNER_PADDING
        + _legend_width(card_width)
        + RIGHT_MARGIN
    )


def _columns_right_edge(card_width: float) -> float:
    return _legend_left(card_width) - INNER_PADDING


def _legend_left(card_width: float) -> float:
    return _total_width(card_width) - RIGHT_MARGIN - _legend_width(card_width)


def _column_gap(card_width: float) -> float:
    usable_width = _columns_right_edge(card_width) - LEFT_MARGIN - 8 * card_width
    return usable_width / 7


def render_curriculum_diagram(curriculum: LocalizedCurriculum, output_path: str | Path) -> Path:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    _configure_fonts()
    card_width = _card_width(curriculum)
    placed = _layout_courses(curriculum, card_width)
    canvas_height = _compute_canvas_height(placed)
    figure, axis = plt.subplots(figsize=(_total_width(card_width), canvas_height))
    axis.set_xlim(0, _total_width(card_width))
    axis.set_ylim(0, canvas_height)
    axis.axis("off")
    figure.subplots_adjust(left=0, right=1, top=1, bottom=0)

    _draw_title(axis, curriculum, card_width)
    _draw_legend(axis, curriculum, card_width)
    _draw_columns(axis, card_width)
    _draw_cards(axis, curriculum, placed)
    _draw_edges(axis, curriculum, placed)
    figure.savefig(
        target,
        format=target.suffix.lstrip(".") or "pdf",
        bbox_inches="tight",
        pad_inches=0.02,
    )
    plt.close(figure)
    return target


def _compute_canvas_height(placed: dict[str, _PlacedCourse]) -> float:
    if not placed:
        return TOP_MARGIN + TITLE_HEIGHT + HEADER_HEIGHT + MIN_CARD_HEIGHT + BOTTOM_MARGIN
    top_y = max(item.y + item.height for item in placed.values())
    bottom_y = min(item.y for item in placed.values())
    return (
        TOP_MARGIN
        + TITLE_HEIGHT
        + HEADER_HEIGHT
        + (top_y - bottom_y)
        + BOTTOM_MARGIN
        + 0.08
    )


def _layout_courses(
    curriculum: LocalizedCurriculum, card_width: float
) -> dict[str, _PlacedCourse]:
    category_order = {
        category.id: index for index, category in enumerate(curriculum.categories)
    }
    semester_buckets: dict[int, list[LocalizedCourse]] = defaultdict(list)
    for course in curriculum.courses:
        semester_buckets[
            min(course.semesters) if course.semesters else 1
        ].append(course)
    for courses in semester_buckets.values():
        courses.sort(
            key=lambda course: (
                category_order.get(course.categoryId, 10_000),
                course.code,
            )
        )
    column_heights: dict[int, float] = defaultdict(
        lambda: TOP_MARGIN + TITLE_HEIGHT + HEADER_HEIGHT
    )
    prepared: dict[int, list[tuple[LocalizedCourse, list[str], float]]] = defaultdict(list)
    for semester in range(1, 9):
        for course in semester_buckets.get(semester, []):
            lines = _build_card_lines(course)
            height = CARD_LINE_HEIGHT * len(lines) + 2 * CARD_TEXT_PADDING_Y
            prepared[semester].append((course, lines, height))
            column_heights[semester] += height + CARD_GAP
    canvas_height = (
        max(
            column_heights.values(),
            default=TOP_MARGIN + HEADER_HEIGHT + MIN_CARD_HEIGHT,
        )
        + BOTTOM_MARGIN
    )
    placed: dict[str, _PlacedCourse] = {}
    for semester in range(1, 9):
        x = LEFT_MARGIN + (semester - 1) * (card_width + _column_gap(card_width))
        y = canvas_height - TOP_MARGIN - TITLE_HEIGHT - HEADER_HEIGHT
        for course, lines, height in prepared.get(semester, []):
            y -= height
            placed[course.code] = _PlacedCourse(
                course=course, x=x, y=y, width=card_width, height=height, lines=lines
            )
            y -= CARD_GAP
    return placed


def _draw_title(axis: Axes, curriculum: LocalizedCurriculum, card_width: float) -> None:
    axis.text(
        _columns_right_edge(card_width) / 2,
        axis.get_ylim()[1] - TOP_MARGIN,
        curriculum.meta.title,
        ha="center",
        va="top",
        fontsize=TITLE_FONT_SIZE,
        fontweight="bold",
    )


def _draw_columns(axis: Axes, card_width: float) -> None:
    height = axis.get_ylim()[1]
    column_top = height - TOP_MARGIN - TITLE_HEIGHT
    for semester in range(1, 9):
        x = LEFT_MARGIN + (semester - 1) * (card_width + _column_gap(card_width))
        axis.text(
            x + card_width / 2,
            column_top,
            f"Semester {semester}",
            ha="center",
            va="top",
            fontsize=HEADER_FONT_SIZE,
            fontweight="bold",
        )
        axis.plot(
            [x - 0.08, x - 0.08],
            [BOTTOM_MARGIN / 2, column_top - 0.16],
            color="#E0E0E0",
            linewidth=1,
        )


def _module_pattern(module_id: str) -> str | None:
    normalized = module_id.casefold()
    if normalized.startswith("module-1"):
        return MODULE_HATCHES["module-1"]
    if normalized.startswith("module-2"):
        return MODULE_HATCHES["module-2"]
    return None


def _pattern_for_module_ids(module_ids: list[str]) -> str | None:
    patterns = {
        pattern
        for module_id in module_ids
        if (pattern := _module_pattern(module_id))
    }
    if len(patterns) > 1:
        return "+"
    return next(iter(patterns), None)


def _draw_pattern_fill(
    axis: Axes,
    x: float,
    y: float,
    width: float,
    height: float,
    color: str,
    pattern: str | None,
    clip_path: Rectangle | FancyBboxPatch,
    zorder: int,
) -> None:
    if not pattern:
        return
    background = Rectangle(
        (x, y),
        width,
        height,
        linewidth=0,
        edgecolor="none",
        facecolor=color,
        alpha=MODULE_PATTERN_ALPHA,
        zorder=zorder,
    )
    background.set_clip_path(clip_path)
    axis.add_patch(background)
    if pattern in {"|", "+"}:
        line_x = x + MODULE_PATTERN_SPACING / 2
        while line_x < x + width:
            line = Line2D(
                [line_x, line_x],
                [y, y + height],
                color=color,
                linewidth=MODULE_PATTERN_LINEWIDTH,
                alpha=0.5,
                zorder=zorder + 0.1,
            )
            line.set_clip_path(clip_path)
            axis.add_line(line)
            line_x += MODULE_PATTERN_SPACING
    if pattern in {"-", "+"}:
        line_y = y + MODULE_PATTERN_SPACING / 2
        while line_y < y + height:
            line = Line2D(
                [x, x + width],
                [line_y, line_y],
                color=color,
                linewidth=MODULE_PATTERN_LINEWIDTH,
                alpha=0.5,
                zorder=zorder + 0.1,
            )
            line.set_clip_path(clip_path)
            axis.add_line(line)
            line_y += MODULE_PATTERN_SPACING


def _draw_cards(
    axis: Axes, curriculum: LocalizedCurriculum, placed: dict[str, _PlacedCourse]
) -> None:
    category_colors = {
        category.id: category.color for category in curriculum.categories
    }

    for placed_course in placed.values():
        course = placed_course.course
        color = category_colors.get(course.categoryId, "#4E79A7")
        pattern = _pattern_for_module_ids(course.moduleIds)

        card = FancyBboxPatch(
            (placed_course.x, placed_course.y),
            placed_course.width,
            placed_course.height,
            boxstyle="round,pad=0.02,rounding_size=0.05",
            linewidth=1.4,
            edgecolor=color,
            facecolor="#FFFFFF",
        )
        axis.add_patch(card)
        _draw_pattern_fill(
            axis,
            placed_course.x,
            placed_course.y,
            placed_course.width,
            placed_course.height,
            color,
            pattern,
            card,
            1,
        )

        axis.text(
            placed_course.x + CARD_TEXT_PADDING_X,
            placed_course.y + placed_course.height - CARD_TEXT_PADDING_Y,
            "\n".join(placed_course.lines),
            ha="left",
            va="top",
            fontsize=CARD_FONT_SIZE,
            linespacing=1.12,
            wrap=True,
            clip_path=card,
            clip_on=True,
            zorder=2,
        )


def _draw_edges(
    axis: Axes, curriculum: LocalizedCurriculum, placed: dict[str, _PlacedCourse]
) -> None:
    course_codes = {course.code for course in curriculum.courses}
    edges = list(_build_edges(curriculum))
    for edge in edges:
        if (
            edge.source not in course_codes
            or edge.source not in placed
            or edge.target not in placed
        ):
            continue
        source = placed[edge.source]
        target = placed[edge.target]
        start_x = source.x + source.width
        start_y = source.y + source.height / 2
        end_x = target.x
        end_y = target.y + target.height / 2
        color, linestyle = LINE_STYLES[edge.edge_type]
        if edge.or_group_id is not None:
            color = OR_COLOR
        line_patch = FancyArrowPatch(
            (start_x, start_y),
            (end_x, end_y),
            arrowstyle="-",
            mutation_scale=8,
            linewidth=1.35,
            linestyle=linestyle,
            edgecolor=color,
            facecolor=color,
            shrinkA=4,
            shrinkB=4,
            connectionstyle="arc3,rad=0.06",
            zorder=0,
        )
        axis.add_patch(line_patch)
        arrow_patch = FancyArrowPatch(
            (start_x, start_y),
            (end_x, end_y),
            arrowstyle="-|>",
            mutation_scale=16,
            linewidth=0,
            linestyle="solid",
            edgecolor=color,
            facecolor=color,
            shrinkA=4,
            shrinkB=4,
            connectionstyle="arc3,rad=0.06",
            zorder=1,
        )
        axis.add_patch(arrow_patch)


def _build_edges(curriculum: LocalizedCurriculum) -> Iterable[_Edge]:
    for course in curriculum.courses:
        for edge_type, field in (
            ("required", "prerequisites"),
            ("before", "prior"),
            ("concurrent", "corequisites"),
        ):
            expr = getattr(course, field)
            if expr is None:
                continue
            yield from _edges_from_expr(
                expr, course.code, edge_type, f"{course.code}:{field}"
            )


def _edges_from_expr(
    expr: DepExpr, target: str, edge_type: str, group_id: str
) -> Iterable[_Edge]:
    if expr["op"] == "ATOM":
        yield _Edge(source=expr["code"], target=target, edge_type=edge_type)
        return
    if expr["op"] == "OR":
        for index, item in enumerate(expr["items"]):
            nested_group_id = f"{group_id}:or:{index}"
            yield from _edges_from_expr(
                item, target, edge_type, nested_group_id
            )
        return
    for index, item in enumerate(expr["items"]):
        yield from _edges_from_expr(
            item, target, edge_type, f"{group_id}:and:{index}"
        )


def _build_card_lines(course: LocalizedCourse) -> list[str]:
    badge_parts: list[str] = []
    if len(course.semesters) > 1:
        badge_parts.append("S" + "/".join(str(s) for s in course.semesters))
    if len(course.moduleIds) > 1:
        badge_parts.append("shared")
    lines = [course.code]
    lines.extend(textwrap.wrap(course.name, width=TEXT_WRAP_WIDTH) or [course.name])
    lines.append(course.credits.raw)
    if badge_parts:
        lines.extend(
            textwrap.wrap(" | ".join(badge_parts), width=TEXT_WRAP_WIDTH)
        )
    return lines


def _configure_fonts() -> None:
    available = {font.name for font in font_manager.fontManager.ttflist}
    preferred = [
        "Noto Sans CJK JP",
        "Noto Sans",
        "DejaVu Sans",
        "Liberation Sans",
        "Arial Unicode MS",
    ]
    selected = [name for name in preferred if name in available]
    if selected:
        plt.rcParams["font.family"] = "sans-serif"
        plt.rcParams["font.sans-serif"] = selected + ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["ps.fonttype"] = 42


def _compact_legend_label(name: str, credits: int, count: int) -> str:
    wrapped_name = "\n".join(textwrap.wrap(name, width=48) or [name])
    return f"{wrapped_name}\n({credits}cr · {count})"


def _module_legend_label(module: LocalizedModule) -> str:
    return module.name


def _draw_legend(axis: Axes, curriculum: LocalizedCurriculum, card_width: float) -> None:
    entry_count = len(curriculum.categories) + len(curriculum.modules) + 5
    panel_width = _legend_width(card_width)
    panel_height = LEGEND_PANEL_PADDING * 2 + entry_count * LEGEND_ITEM_HEIGHT
    panel_left = _total_width(card_width) - RIGHT_MARGIN - panel_width
    panel_bottom = BOTTOM_MARGIN + LEGEND_OVERLAY_OFFSET
    panel = FancyBboxPatch(
        (panel_left, panel_bottom),
        panel_width,
        panel_height,
        boxstyle="round,pad=0.02,rounding_size=0.05",
        linewidth=1.2,
        edgecolor="#BDBDBD",
        facecolor="#FFFFFF",
        zorder=2,
    )
    axis.add_patch(panel)

    category_patches = [
        Patch(
            facecolor="white",
            edgecolor=category.color,
            linewidth=2,
            label=_compact_legend_label(
                category.name,
                category.totalCredits,
                len(category.courseCodes),
            ),
        )
        for category in curriculum.categories
    ]
    module_patches = [
        Patch(
            facecolor="#9E9E9E",
            edgecolor="#616161",
            linewidth=0.9,
            alpha=MODULE_PATTERN_ALPHA,
            hatch=(
                MODULE_HATCHES["module-1"]
                if module.id.casefold().startswith("module-1")
                else MODULE_HATCHES["module-2"]
                if module.id.casefold().startswith("module-2")
                else ""
            ),
            label=_module_legend_label(module),
        )
        for module in curriculum.modules
    ]
    shared_patch = Patch(
        facecolor="#9E9E9E",
        edgecolor="#616161",
        linewidth=0.9,
        alpha=MODULE_PATTERN_ALPHA,
        hatch="+",
        label="Both modules",
    )
    line_handles = [
        Line2D([0], [0], color=color, linestyle=linestyle, label=label)
        for label, (color, linestyle) in (
            ("Prerequisite", LINE_STYLES["required"]),
            ("Prior study", LINE_STYLES["before"]),
            ("Co-requisite", LINE_STYLES["concurrent"]),
            ("OR branch", (OR_COLOR, "solid")),
        )
    ]
    legend = axis.legend(
        handles=category_patches + module_patches + [shared_patch] + line_handles,
        loc="upper left",
        bbox_to_anchor=(
            panel_left + LEGEND_PANEL_PADDING,
            panel_bottom + panel_height - LEGEND_PANEL_PADDING,
        ),
        bbox_transform=axis.transData,
        frameon=False,
        fontsize=LEGEND_FONT_SIZE,
        handlelength=0.8,
        handletextpad=0.2,
        borderpad=0.02,
        labelspacing=0.22,
        borderaxespad=0,
        alignment="left",
        ncol=1,
        columnspacing=1.0,
    )
    legend.set_zorder(3)
