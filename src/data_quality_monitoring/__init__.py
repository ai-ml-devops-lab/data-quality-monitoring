"""Data quality monitoring toolkit for tabular ML inputs.

@file __init__.py
@brief Exposes package metadata for the data-quality-monitoring project.

The package contains a small but complete monitoring workflow:

- schema validation for expected numeric model features;
- missing-value rate calculation;
- Population Stability Index (PSI) drift detection;
- a Typer-based command-line interface that writes JSON reports.
"""

__version__ = "0.1.0"
