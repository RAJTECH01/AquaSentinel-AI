# V6 CPU feasibility benchmark

Actual local execution; no candidate promoted to production.

| Model | Training pairs | F1 | Recall | Precision | ROC-AUC | Brier ↓ | Predict 158 rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| Frozen calibrated V5 | 14,481 | 0.6746 | 0.8261 | 0.5700 | 0.7147 | 0.2150 | 0.037 s |
| Histogram boosting | 1,000 | 0.6111 | 0.6377 | 0.5867 | 0.6966 | 0.2218 | 0.0011 s |
| XGBoost | 1,000 | 0.5634 | 0.5797 | 0.5479 | 0.6670 | 0.2315 | 0.0007 s |
| TabICL v2 | 1,000 | 0.6294 | 0.6522 | 0.6081 | 0.6864 | 0.2239 | 1.347 s |
| TabPFN V2 weights | 1,000 | 0.6486 | 0.6957 | 0.6076 | 0.7014 | 0.2204 | 6.533 s |

Foundation models improved F1 over matched-context tree baselines in this run, but neither beat frozen V5 F1, recall or Brier score. Unequal training data prevents a fair architecture-only comparison against V5. No statistical superiority claim is made.

## Reproduction and limits

Windows/Python 3.11, CPU PyTorch 2.12.1, two torch threads, approximately 16 GiB RAM. One foundation-model estimator. Versions and split hash are in `protocol.json`; raw probabilities and complete metrics are included.

Seed 42 selects 1,000 training pairs with target years before 2023, and 256 validation pairs with target year 2023. Imputation is fit on training only. Validation chooses the highest-F1 threshold satisfying recall >= 0.8. External labels do not select thresholds. Candidate probabilities are uncalibrated in this experiment.

All models use the same 158 matched CGWB 2023→2024 pairs (69 positives), source PDF checksums and training-location exclusions. This already-inspected external cohort is not a new blind holdout. V5 used 14,481 pairs through 2023 plus its earlier calibration protocol. Its released external evaluation was reproduced exactly (`v5-reproduced.json`), not retrained from scratch.

Batch latency excludes imports/downloads/validation; fit time may include downloads. Memory in JSON is whole-process peak working set. Single-run results are not robust performance estimates. Station-disjoint/geographic validation, repeated seeds, calibration, regression and GNN experiments remain pending. Historical assumed units and external missing features remain limitations.

From backend, in a separate research environment:

```text
python benchmark_v6.py --model tabicl --context 1000 --pdf23 PATH/2023.pdf --pdf24 PATH/2024.pdf --output PATH/results
```

Repeat for `v5`, `hist`, `xgboost`, `tabicl`, `tabpfn`. This script does not overwrite serving artifacts. Keep foundation-model dependencies out of Render runtime.

## Compatibility and licences

- TabICL **2.2.1**, `tabicl-classifier-v2-20260212.ckpt`: CPU fit/predict verified. Core code and official weights use BSD-3-Clause; retain attribution. [Code/licence](https://github.com/soda-inria/tabicl), [weights](https://huggingface.co/jingang/TabICL).
- TabPFN **10.5.0** package with explicitly selected **V2 weights**: CPU fit/predict verified. Package code is Apache-2.0; V2 weights have additional attribution requirements. **Built with TabPFN.** [Code](https://github.com/PriorLabs/TabPFN), [V2 licence](https://huggingface.co/Prior-Labs/TabPFN-v2-clf/blob/main/LICENSE.txt).
- Default **3.5 weights were not benchmarked**: their separate licence restricts non-commercial/non-production use and includes eligibility conditions. Package licence does not grant production permission for all weights. [3.5 licence](https://huggingface.co/Prior-Labs/tabpfn_3_5/blob/main/LICENSE).
- No paid inference API was used. Downloads had a transient DNS warning for optional TabPFN config; model inference completed successfully.

## PDF security fix

Removed ReportLab/Pillow runtime dependency instead of suppressing CVE-2026-137940. Text/vector PDF exports preserve counts, filters, dates, source references and cautions. Quality-report styling is simpler. Existing English/WinAnsi scope is preserved; Tamil font embedding and images are not supported. CSV retains Unicode.

82 backend tests and GitHub Actions run **52490966981** passed, including dependency audit and browser PDF downloads. Backend commit `b31d47e` is live. Live historical PDF was downloaded and independently parsed; the subsequent live quality request encountered a local DNS failure, so only its CI/local verification is confirmed at this point.
