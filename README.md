# Data Quality Monitoring

A lightweight Python template for validating tabular ML inputs before they reach a model or a batch scoring job.

The project compares a trusted reference dataset with a current dataset and produces a JSON report that can be used in CI/CD, scheduled jobs, or model monitoring pipelines.

## What This Solves

ML systems often fail quietly when upstream data changes. This repository demonstrates how to catch those issues early with:

- schema validation for required numeric columns;
- non-null checks for model input features;
- missing-value rate monitoring;
- Population Stability Index (PSI) drift checks;
- configurable alert thresholds;
- a small command-line interface;
- tests, static analysis, Docker packaging, and GitHub Actions.

## Project Structure

```text
data-quality-monitoring/
├── docs/
│   └── DATA_CONTRACTS.md
├── examples/
│   ├── current.csv
│   └── reference.csv
├── src/
│   └── data_quality_monitoring/
│       ├── __init__.py
│       ├── checks.py
│       └── cli.py
├── tests/
│   └── test_checks.py
├── Dockerfile
├── Makefile
├── pyproject.toml
└── README.md
```

## Local Quickstart

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
python -m data_quality_monitoring.cli examples/reference.csv examples/current.csv
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -q
python -m data_quality_monitoring.cli examples/reference.csv examples/current.csv
```

## CLI Usage

Run the default check:

```bash
dq-check examples/reference.csv examples/current.csv
```

Write the report to a custom location:

```bash
dq-check examples/reference.csv examples/current.csv --output reports/dq_report.json
```

Adjust monitoring thresholds:

```bash
dq-check examples/reference.csv examples/current.csv \
  --psi-threshold 0.15 \
  --missing-rate-threshold 0.02
```

The command exits with status code `1` when any schema or metric threshold check fails. That makes it suitable for CI gates and scheduled monitoring jobs.

## Report Format

The CLI writes a JSON report similar to:

```json
{
  "schema": [
    {
      "passed": true,
      "message": "schema contract passed"
    }
  ],
  "drift": {
    "psi": {
      "age": 0.0,
      "income": 0.0
    },
    "threshold": 0.2
  },
  "missing_values": {
    "rates": {
      "age": 0.0,
      "income": 0.0
    },
    "threshold": 0.05
  },
  "thresholds": [
    {
      "passed": true,
      "message": "metric thresholds passed"
    }
  ],
  "failed": false
}
```

## Data Quality Checks

### Schema Validation

The schema check verifies that every monitored numeric column from the reference dataset exists in the current dataset, contains no null values, and is still numeric.

### Missing-Value Monitoring

The missing-value check calculates the null rate per monitored column. A column fails when its rate is higher than `--missing-rate-threshold`.

### PSI Drift Monitoring

Population Stability Index compares the current feature distribution against the reference distribution. A column fails when its PSI is higher than `--psi-threshold`.

The implementation derives quantile bins from the reference dataset and adds two explicit outlier buckets: one for current values below the reference minimum and one for current values above the reference maximum. This keeps out-of-range values visible in the drift score instead of silently folding them into normal reference bins.

Common PSI interpretation:

| PSI Range | Interpretation |
| --- | --- |
| `< 0.1` | No meaningful drift |
| `0.1 - 0.2` | Moderate drift |
| `> 0.2` | Significant drift |

These ranges are guidelines. Production thresholds should be calibrated per feature and business context.

## Development Commands

```bash
make install
make test
make run
make docs
make docker-build
```

Equivalent manual checks:

```bash
ruff check .
mypy src
pytest -q --cov=src --cov-report=term-missing
```

## API Documentation

The Python modules use detailed module headers and Google-style docstrings for
public data structures, functions, arguments, return values, raised exceptions,
and side effects. The style is intentionally close to Doxygen in spirit: the
documentation lives next to the implementation and can be regenerated whenever
the code changes.

This repository uses `pdoc` to build static HTML API documentation from those
docstrings.

Install the development dependencies first:

```bash
pip install -e ".[dev]"
```

Build the API documentation:

```bash
make docs
```

Equivalent manual command:

```bash
python -m pdoc --output-directory docs/api data_quality_monitoring
```

The generated HTML is written to:

```text
docs/api/
```

`docs/api/` is ignored by Git because it is generated output. Commit the source
docstrings and Markdown documentation instead, then rebuild the HTML locally or
in CI when needed.

Documentation conventions used in this project:

- every Python source file starts with a module-level header that explains its
  purpose and ownership boundary;
- public classes and functions document their arguments, return values, and
  failure behavior;
- CLI functions document file-system side effects and exit-code behavior;
- tests describe the scenario they protect, especially for CSV-based regression
  cases.

## Docker

Build the image:

```bash
docker build -t data-quality-monitoring:local .
```

Run the default example check:

```bash
docker run --rm data-quality-monitoring:local
```

## CI/CD Usage

The repository includes GitHub Actions for:

- linting with Ruff;
- type checking with mypy;
- running tests with coverage;
- building the Docker image;
- publishing a container image on version tags.

In a production ML platform, this check can run before model scoring, before feature table promotion, or as a scheduled monitor against fresh production data.

## Next Steps

Useful extensions for real systems include:

- loading explicit contracts from YAML or JSON;
- adding categorical drift checks;
- adding range and uniqueness constraints;
- sending failed reports to Slack, Teams, or PagerDuty;
- storing historical reports in object storage;
- exporting metrics to Prometheus or OpenTelemetry.
