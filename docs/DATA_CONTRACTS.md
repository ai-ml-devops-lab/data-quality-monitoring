# Data Contracts

A data contract defines the columns, types, nullability rules, and accepted ranges that downstream ML systems rely on.

## Contract Scope

This project uses a lightweight in-code contract:

- numeric columns are inferred from the reference dataset;
- those columns must exist in the current dataset;
- those columns must remain numeric;
- those columns are treated as non-nullable model inputs.

That is enough for a compact portfolio template, but production systems should usually store contracts in a versioned YAML, JSON, or registry-backed format.

## Recommended Contract Fields

For real projects, add:

- owner and SLA;
- feature description;
- expected logical type;
- nullable or non-nullable behavior;
- allowed value ranges;
- allowed categorical values;
- PII classification;
- freshness expectations;
- producer and consumer services;
- backfill strategy;
- rollback plan when a producer breaks the contract.

## Monitoring Policy

Recommended quality gates:

- fail fast when required columns are missing;
- fail fast when required numeric columns become non-numeric;
- fail when missing-value rates exceed the configured threshold;
- alert when PSI crosses the warning threshold;
- treat values outside the reference range as explicit drift buckets;
- block automated model promotion when critical features drift significantly.

## Example YAML Contract

```yaml
dataset: customer_features
owner: ml-platform
sla: daily by 07:00 UTC
features:
  - name: age
    type: numeric
    nullable: false
    min: 18
    max: 100
    pii: false
  - name: income
    type: numeric
    nullable: false
    min: 0
    pii: true
thresholds:
  psi: 0.2
  missing_rate: 0.05
```

The current code keeps the contract intentionally small, but this structure is a natural next step if the project grows into a real monitoring service.
