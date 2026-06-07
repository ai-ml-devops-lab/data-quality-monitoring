"""Regression tests for data quality checks and CSV-based CLI behavior.

@file test_checks.py
@brief Verifies schema validation, missing-value monitoring, PSI drift
    detection, threshold evaluation, and end-to-end CLI report generation.

The tests intentionally mix focused unit tests with small integration tests.
Unit tests validate pure functions from ``checks.py``. CLI tests write temporary
CSV files, run the Typer application, and assert the expected JSON report shape
and exit code for realistic monitoring scenarios.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
from typer.testing import CliRunner

from data_quality_monitoring.checks import (
    ColumnContract,
    drift_report,
    evaluate_thresholds,
    missing_rate_report,
    population_stability_index,
    validate_schema,
)
from data_quality_monitoring.cli import app

runner = CliRunner()


def run_cli_with_csv(
    case_name: str,
    reference_csv: str,
    current_csv: str,
    extra_args: list[str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Run the CLI against temporary CSV files and return its report.

    Args:
        case_name: Stable name used for the temporary test directory.
        reference_csv: Full CSV content for the baseline dataset.
        current_csv: Full CSV content for the monitored dataset.
        extra_args: Optional additional CLI arguments.

    Returns:
        Tuple containing the CLI exit code and parsed JSON report.
    """

    case_dir = Path(".tmp") / "csv-tests" / case_name
    shutil.rmtree(case_dir, ignore_errors=True)
    case_dir.mkdir(parents=True, exist_ok=True)
    reference = case_dir / "reference.csv"
    current = case_dir / "current.csv"
    output = case_dir / "report.json"

    try:
        reference.write_text(reference_csv, encoding="utf-8")
        current.write_text(current_csv, encoding="utf-8")

        args = [str(reference), str(current), "--output", str(output)]
        if extra_args:
            args.extend(extra_args)

        result = runner.invoke(app, args)

        assert output.exists(), result.output
        return result.exit_code, json.loads(output.read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(case_dir, ignore_errors=True)


def test_validate_schema_passes() -> None:
    """Validate that a complete numeric dataframe satisfies the contract."""

    frame = pd.DataFrame({"age": [1, 2], "income": [10.0, 11.0]})
    results = validate_schema(
        frame,
        [ColumnContract("age", "numeric"), ColumnContract("income", "numeric")],
    )
    assert all(result.passed for result in results)


def test_validate_schema_detects_missing_column() -> None:
    """Validate that a missing required column is reported as a schema failure."""

    frame = pd.DataFrame({"age": [1, 2]})
    results = validate_schema(frame, [ColumnContract("income", "numeric")])
    assert not results[0].passed


def test_drift_report() -> None:
    """Validate that drift reports include one PSI score per monitored column."""

    reference = pd.DataFrame({"x": list(range(100))})
    current = pd.DataFrame({"x": list(range(50, 150))})
    report = drift_report(reference, current, ["x"])
    assert report["x"] >= 0


def test_population_stability_index_counts_out_of_range_values() -> None:
    """Validate that PSI reacts to values below or above the reference range."""

    reference = pd.Series([10, 20, 30, 40, 50])
    high_current = pd.Series([100, 110, 120, 130, 140])
    low_current = pd.Series([-50, -40, -30, -20, -10])

    assert population_stability_index(reference, high_current) > 0.2
    assert population_stability_index(reference, low_current) > 0.2


def test_missing_rate_report() -> None:
    """Validate per-column missing-value rate calculation."""

    frame = pd.DataFrame({"x": [1.0, None, 3.0], "y": [None, None, 1.0]})
    report = missing_rate_report(frame, ["x", "y"])

    assert report["x"] == 1 / 3
    assert report["y"] == 2 / 3


def test_evaluate_thresholds_detects_failures() -> None:
    """Validate that PSI and missing-rate threshold violations are reported."""

    results = evaluate_thresholds(
        psi={"age": 0.31},
        missing_rates={"income": 0.10},
        psi_threshold=0.2,
        missing_rate_threshold=0.05,
    )

    assert len(results) == 2
    assert all(not result.passed for result in results)


def test_cli_accepts_matching_csv_files() -> None:
    """Run the CLI with matching CSV files and expect a passing report."""

    exit_code, report = run_cli_with_csv(
        case_name="matching",
        reference_csv="age,income\n25,50000\n30,62000\n40,80000\n35,72000\n50,90000\n",
        current_csv="age,income\n25,50000\n30,62000\n40,80000\n35,72000\n50,90000\n",
    )

    assert exit_code == 0
    assert report["failed"] is False
    assert report["schema"][0]["message"] == "schema contract passed"
    assert report["drift"]["psi"] == {"age": 0.0, "income": 0.0}
    assert report["missing_values"]["rates"] == {"age": 0.0, "income": 0.0}


def test_cli_fails_when_required_csv_column_is_missing() -> None:
    """Run the CLI with a missing CSV column and expect a schema failure."""

    exit_code, report = run_cli_with_csv(
        case_name="missing-column",
        reference_csv="age,income\n25,50000\n30,62000\n40,80000\n",
        current_csv="age\n25\n30\n40\n",
    )

    assert exit_code == 1
    assert report["failed"] is True
    assert report["schema"] == [{"passed": False, "message": "missing column: income"}]
    assert report["drift"]["psi"] == {"age": 0.0}
    assert report["missing_values"]["rates"] == {"age": 0.0}


def test_cli_reports_non_numeric_csv_column_without_crashing() -> None:
    """Run the CLI with a non-numeric CSV column and expect a clean report."""

    exit_code, report = run_cli_with_csv(
        case_name="non-numeric",
        reference_csv="age,income\n25,50000\n30,62000\n40,80000\n",
        current_csv="age,income\n25,low\n30,medium\n40,high\n",
    )

    assert exit_code == 1
    assert report["failed"] is True
    assert report["schema"] == [{"passed": False, "message": "column is not numeric: income"}]
    assert report["drift"]["psi"] == {"age": 0.0}
    assert report["missing_values"]["rates"] == {"age": 0.0}


def test_cli_fails_when_csv_missing_rate_exceeds_threshold() -> None:
    """Run the CLI with null CSV values and expect missing-rate failures."""

    exit_code, report = run_cli_with_csv(
        case_name="missing-rate",
        reference_csv="age,income\n25,50000\n30,62000\n40,80000\n35,72000\n",
        current_csv="age,income\n25,50000\n,62000\n40,\n35,72000\n",
    )

    assert exit_code == 1
    assert report["failed"] is True
    assert {"passed": False, "message": "null values in non-nullable column: age"} in report[
        "schema"
    ]
    assert {
        "passed": False,
        "message": "null values in non-nullable column: income",
    } in report["schema"]
    assert report["missing_values"]["rates"] == {"age": 0.25, "income": 0.25}
    assert {
        "passed": False,
        "message": "missing rate above threshold for age: 0.2500 > 0.0500",
    } in report["thresholds"]
    assert {
        "passed": False,
        "message": "missing rate above threshold for income: 0.2500 > 0.0500",
    } in report["thresholds"]


def test_cli_fails_when_current_csv_values_are_outside_reference_range() -> None:
    """Run the CLI with out-of-range current values and expect PSI drift."""

    exit_code, report = run_cli_with_csv(
        case_name="out-of-range",
        reference_csv="age,income\n25,50000\n30,62000\n40,80000\n35,72000\n50,90000\n",
        current_csv="age,income\n25,200000\n30,210000\n40,220000\n35,230000\n50,240000\n",
    )

    assert exit_code == 1
    assert report["failed"] is True
    assert report["schema"][0]["message"] == "schema contract passed"
    assert report["drift"]["psi"]["age"] == 0.0
    assert report["drift"]["psi"]["income"] > 0.2
    assert {
        "passed": False,
        "message": (
            f"psi above threshold for income: "
            f"{report['drift']['psi']['income']:.4f} > 0.2000"
        ),
    } in report["thresholds"]
