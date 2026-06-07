"""Core data quality checks for tabular machine-learning inputs.

@file checks.py
@brief Implements schema validation, missing-value monitoring, PSI drift
    detection, and threshold evaluation.

This module contains the reusable domain logic used by the command-line
interface. It intentionally avoids file-system and CLI concerns so the checks
can be unit tested independently and embedded in batch jobs, CI gates, or
scheduled monitoring pipelines.

The monitoring model is reference-based:

- the reference dataset defines the expected numeric feature set;
- the current dataset is validated against that expected feature set;
- numeric drift is measured with Population Stability Index (PSI);
- missing-value rates and PSI values are evaluated against explicit thresholds.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

DEFAULT_PSI_THRESHOLD = 0.2
DEFAULT_MISSING_RATE_THRESHOLD = 0.05


@dataclass(frozen=True)
class ColumnContract:
    """Declarative schema rule for a single input feature.

    Attributes:
        name: Column name expected in the monitored dataset.
        dtype: Logical type expected by the downstream model. Currently, the
            built-in validator supports ``numeric`` columns.
        nullable: Whether null values are allowed for the column.

    Notes:
        The project currently infers contracts from the reference CSV. In a
        production setup, these objects can be loaded from a versioned YAML,
        JSON, or registry-backed data contract.
    """

    name: str
    dtype: str
    nullable: bool = False


@dataclass(frozen=True)
class CheckResult:
    """Human-readable result for one data quality check.

    Attributes:
        passed: ``True`` when the individual check succeeded.
        message: Stable, report-friendly text explaining the outcome.
    """

    passed: bool
    message: str


def validate_schema(frame: pd.DataFrame, contract: list[ColumnContract]) -> list[CheckResult]:
    """Validate a dataframe against a column-level contract.

    The function checks column presence, non-null constraints, and basic numeric
    type compatibility. It returns failure results when violations are found and
    a single passing result when the full contract is satisfied.

    Args:
        frame: Dataset to validate. In normal CLI usage this is the current
            dataset being checked before model scoring.
        contract: Ordered list of expected column rules.

    Returns:
        A list of check results. The list contains one passing result when the
        full contract succeeds, otherwise one or more failing results.
    """

    results: list[CheckResult] = []
    for column in contract:
        if column.name not in frame.columns:
            results.append(CheckResult(False, f"missing column: {column.name}"))
            continue
        if not column.nullable and frame[column.name].isna().any():
            results.append(CheckResult(False, f"null values in non-nullable column: {column.name}"))
        if column.dtype == "numeric" and not pd.api.types.is_numeric_dtype(frame[column.name]):
            results.append(CheckResult(False, f"column is not numeric: {column.name}"))
    if not results:
        return [CheckResult(True, "schema contract passed")]
    return results


def population_stability_index(
    reference: pd.Series,
    current: pd.Series,
    bins: int = 10,
    epsilon: float = 1e-6,
) -> float:
    """Calculate Population Stability Index for one numeric feature.

    PSI compares the distribution of a current feature sample against a reference
    sample. Values near zero indicate similar distributions, while larger values
    suggest potential drift. The reference sample defines quantile-based bins,
    plus separate buckets for values below the reference minimum and above the
    reference maximum.

    Args:
        reference: Trusted baseline values for one numeric feature.
        current: Newly observed values for the same numeric feature.
        bins: Number of quantile bins to derive from the reference sample.
        epsilon: Lower bound used to avoid division by zero and ``log(0)``.

    Returns:
        PSI score as a floating-point value. Values above ``0.2`` are often
        treated as significant drift, but thresholds should be calibrated per
        feature and business context.

    Raises:
        ValueError: Raised when either input series has no non-null values.

    Notes:
        The two outlier buckets make range breaks explicit. For example, if the
        reference maximum is ``90000`` and current values move to ``200000``,
        those values are counted in the above-reference bucket instead of being
        hidden inside the last regular histogram bin.
    """

    ref = reference.dropna().astype(float).to_numpy()
    cur = current.dropna().astype(float).to_numpy()
    if ref.size == 0 or cur.size == 0:
        raise ValueError("reference and current series must contain values")

    edges = np.quantile(ref, np.linspace(0, 1, bins + 1))
    edges = np.unique(edges)
    if edges.size < 2:
        return 0.0

    ref_counts = _histogram_with_outlier_buckets(ref, edges)
    cur_counts = _histogram_with_outlier_buckets(cur, edges)
    ref_pct = ref_counts / max(ref_counts.sum(), 1)
    cur_pct = cur_counts / max(cur_counts.sum(), 1)
    ref_pct = np.clip(ref_pct, epsilon, None)
    cur_pct = np.clip(cur_pct, epsilon, None)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


def _histogram_with_outlier_buckets(values: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """Count values in reference bins plus below-min and above-max buckets.

    Args:
        values: Numeric sample to count.
        edges: Sorted histogram bin edges derived from the reference sample.

    Returns:
        Counts for ``below reference minimum``, all regular reference bins, and
        ``above reference maximum`` in that order.
    """

    lower_bound = edges[0]
    upper_bound = edges[-1]
    below_range = int(np.sum(values < lower_bound))
    above_range = int(np.sum(values > upper_bound))
    in_range = values[(values >= lower_bound) & (values <= upper_bound)]
    in_range_counts, _ = np.histogram(in_range, bins=edges)
    return np.concatenate(([below_range], in_range_counts, [above_range]))


def drift_report(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    numeric_columns: list[str],
) -> dict[str, float]:
    """Return PSI scores for all monitored numeric columns.

    Args:
        reference: Baseline dataset.
        current: Dataset currently being monitored.
        numeric_columns: Numeric columns that should be compared.

    Returns:
        Mapping from column name to PSI score.
    """

    return {
        column: population_stability_index(reference[column], current[column])
        for column in numeric_columns
    }


def missing_rate_report(frame: pd.DataFrame, columns: list[str]) -> dict[str, float]:
    """Return the missing-value rate for each monitored column.

    Args:
        frame: Dataset to inspect.
        columns: Columns for which null rates should be calculated.

    Returns:
        Mapping from column name to null fraction in the range ``0.0`` to
        ``1.0``. Columns not present in the frame are skipped because schema
        validation reports missing columns separately.
    """

    return {
        column: float(frame[column].isna().mean())
        for column in columns
        if column in frame.columns
    }


def evaluate_thresholds(
    psi: dict[str, float],
    missing_rates: dict[str, float],
    psi_threshold: float = DEFAULT_PSI_THRESHOLD,
    missing_rate_threshold: float = DEFAULT_MISSING_RATE_THRESHOLD,
) -> list[CheckResult]:
    """Evaluate drift and missing-value metrics against alert thresholds.

    Args:
        psi: Per-column PSI scores.
        missing_rates: Per-column missing-value rates.
        psi_threshold: Maximum accepted PSI score before a drift failure is
            reported.
        missing_rate_threshold: Maximum accepted null fraction before a
            missing-value failure is reported.

    Returns:
        A single passing result when every metric is within threshold, otherwise
        one failing result per threshold violation.
    """

    results: list[CheckResult] = []
    for column, value in psi.items():
        if value > psi_threshold:
            results.append(
                CheckResult(
                    False,
                    f"psi above threshold for {column}: {value:.4f} > {psi_threshold:.4f}",
                )
            )

    for column, value in missing_rates.items():
        if value > missing_rate_threshold:
            results.append(
                CheckResult(
                    False,
                    f"missing rate above threshold for {column}: "
                    f"{value:.4f} > {missing_rate_threshold:.4f}",
                )
            )

    if not results:
        return [CheckResult(True, "metric thresholds passed")]
    return results
