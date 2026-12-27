# Expiry Date Ablation Summary

- **Source run:** `results\runs\20261226T120913Z\raw.jsonl`
- **Mode:** `live`
- **Evaluated code samples:** 10

| Configuration | Failures Found (95% Wilson CI) | LLM-Only Failures (95% Wilson CI) | False Alarms (95% Wilson CI) | Repair Success (95% Wilson CI) |
| --- | --- | --- | --- | --- |
| (a) Baseline (no LLM) | 0/10 0.0% (0.0%–27.8%) | — | 0/10 0.0% (0.0%–27.8%) | — |
| (b) Baseline + LLM rules/dates | 7/10 70.0% (39.7%–89.2%) | 7/10 70.0% (39.7%–89.2%) | 7/10 70.0% (39.7%–89.2%) | — |
| (c) Full pipeline + repair | 1/10 10.0% (1.8%–40.4%) | — | 0/10 0.0% (0.0%–27.8%) | 0/1 0.0% (0.0%–79.3%) |

> **False alarm definition:** A reported failure that the hand-written reference solution also exhibits under the same configuration.
