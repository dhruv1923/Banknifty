# Reproducibility Protocol

## 1. Single-Command Reproduction
Every experiment, table, figure, and report can be generated reproducibly using:

```bash
python scripts/run_analysis.py
```

## 2. Experiment Registry & Provenance Tracking
Every pipeline run creates an entry in `experiments` table and outputs `data/metadata/provenance_registry.json`.

Logged parameters:
- Unique `experiment_id` UUID.
- UTC Execution Timestamp.
- Git commit hash.
- Data SHA-256 Checksum.
- Full YAML settings configuration snapshot.

## 3. Deterministic Seed
All statistical simulations, bootstrap standard errors, and portfolio sorting algorithms use a fixed global random seed: `SEED = 42`.
