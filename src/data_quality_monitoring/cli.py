"""Command-line entry point for data quality monitoring reports.

@file cli.py
@brief Reads reference and current CSV files, runs the core checks, and writes a
    JSON report for humans, CI pipelines, and scheduled monitoring jobs.

The CLI keeps orchestration separate from the check implementations in
``checks.py``. It is responsible for loading CSV files, inferring the numeric
feature contract from the reference dataset, filtering metric-compatible
columns, serializing results, and setting the process exit code.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import typer

from data_quality_monitoring.checks import (
    DEFAULT_MISSING_RATE_THRESHOLD,
    DEFAULT_PSI_THRESHOLD,
    ColumnContract,
    drift_report,
    evaluate_thresholds,
    missing_rate_report,
    validate_schema,
)

app = typer.Typer(help="Run data quality and drift checks.")


@app.command()
def main(
    reference_csv: Path,
    current_csv: Path,
    output: Path = Path("dq_report.json"),
    psi_threshold: float = DEFAULT_PSI_THRESHOLD,
    missing_rate_threshold: float = DEFAULT_MISSING_RATE_THRESHOLD,
) -> None:
    """Compare a reference dataset with a current dataset and write a JSON report.

    Args:
        reference_csv: Path to the trusted baseline CSV file. Numeric columns in
            this file define the monitored feature contract.
        current_csv: Path to the newly observed CSV file that should be checked.
        output: Destination path for the generated JSON report.
        psi_threshold: Maximum accepted PSI score before the command fails.
        missing_rate_threshold: Maximum accepted null fraction before the
            command fails.

    Side Effects:
        Writes a JSON report to ``output`` and prints the same report to stdout.
        Raises ``typer.Exit(1)`` when schema validation or metric thresholds
        fail so the command can be used as a CI/CD gate.
    """

    reference = pd.read_csv(reference_csv)
    current = pd.read_csv(current_csv)
    numeric_columns = [
        column for column in reference.columns if pd.api.types.is_numeric_dtype(reference[column])
    ]
    metric_columns = [
        column
        for column in numeric_columns
        if column in current.columns and pd.api.types.is_numeric_dtype(current[column])
    ]
    contract = [ColumnContract(name=column, dtype="numeric") for column in numeric_columns]

    schema_results = validate_schema(current, contract)
    psi = drift_report(reference, current, metric_columns)
    missing_rates = missing_rate_report(current, metric_columns)
    threshold_results = evaluate_thresholds(
        psi=psi,
        missing_rates=missing_rates,
        psi_threshold=psi_threshold,
        missing_rate_threshold=missing_rate_threshold,
    )

    report = {
        "schema": [asdict(result) for result in schema_results],
        "drift": {
            "psi": psi,
            "threshold": psi_threshold,
        },
        "missing_values": {
            "rates": missing_rates,
            "threshold": missing_rate_threshold,
        },
        "thresholds": [asdict(result) for result in threshold_results],
        "failed": any(not result.passed for result in schema_results + threshold_results),
    }
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    typer.echo(json.dumps(report, indent=2))
    if report["failed"]:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
