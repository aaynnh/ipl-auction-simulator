# IPL auction simulator: Stage 1 (data audit and canonical tables)

Run from this folder. Nothing needs unzipping; the scripts read the supplied zip directly.

    pip install pandas tabulate pytest
    python src/stage1_audit.py --zip /path/to/IPL_auction_data_csv.zip     # reports/AUDIT.md, audit_checks.csv, coverage_by_season.csv
    python src/stage1_build.py --zip /path/to/IPL_auction_data_csv.zip     # canonical/*.csv, reports/proposed_links.csv
    IPL_ZIP=/path/to/IPL_auction_data_csv.zip python -m pytest tests -q    # 14 invariants

config/ holds the hand-made decisions (all editable, all reviewed by eye):
- id_overrides.csv   which shared player IDs are real spelling variants (keep) and which are different people (reject)
- id_additions.csv   bought players the source failed to link to match data, with the match-data name to link them to
- franchises.csv     franchise continuity rules (Deccan Chargers and Sunrisers are kept separate, etc.)

canonical/ is what later stages read. Money is integer rupees. Opening purses, squad limits, RTM and increment rules are
left blank in auction_events.csv on purpose: they are not in the supplied files and are filled in Stage 3 from verified sources.

## Stage 2: baseline valuation models

    python src/stage2_features.py --zip /path/to/IPL_auction_data_csv.zip   # canonical/features_stage2.csv (leak-safe)
    python src/stage2_models.py                                              # chronological CV; reports/stage2_*_cv.csv
    python src/stage2_report.py                                              # reports/STAGE2.md, models/*.cbm, 2026 predictions
    IPL_ZIP=/path/to/IPL_auction_data_csv.zip python -m pytest tests -q      # 23 checks incl. a future-data perturbation test

Read reports/STAGE2.md first: the verdict is at the end. models/ holds the CatBoost files trained before 2026 (used for the test)
and, for the sale model, one trained on everything.
