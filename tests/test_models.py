from curriculum_visualizer.models import Credits, ValidationReport


def test_credits_model() -> None:
    credits = Credits(total=3, lecture=2, tutorial=1, practice=0, selfStudy=6, raw="3(2-1-0-6)")
    assert credits.total == 3
    assert credits.raw == "3(2-1-0-6)"


def test_validation_report_defaults() -> None:
    report = ValidationReport()
    assert report.skippedRows == []
    assert report.malformedCells == []
    assert report.unresolvedDependencyCodes == []
    assert report.mergeConflicts == []
