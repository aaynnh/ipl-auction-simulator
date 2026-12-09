# Stage 2: baseline valuation models

Everything below is recomputed by `src/stage2_models.py` and `src/stage2_report.py`. Folds train on all earlier auctions and test on the next one. Model choice used the CV folds only; the 2026 auction was scored once at the end.

## 1. Will a listed player be bought? (sale probability)

Population: everyone on the final auction list who was sold or not sold, in the 11 auctions with a usable list ([2012, 2013, 2014, 2017, 2018, 2020, 2022, 2023, 2024, 2025, 2026]). 2019 and 2021 are excluded because unsold players have no base price there, which would leak the answer. n = 4194. The label is therefore "bought, among everyone on the list". The files only say whether a player was actually called to the hammer for a few auctions (2023 and 2026 fully, 2014-17 and 2024 partly). An early version that dropped the known never-called players only in those years made the 2026 sale rate look like 49% against 19-38% in other years and wrecked calibration, so the definition was made the same for every year.

### Cross-validation, tests on [2017, 2018, 2020, 2022, 2023, 2024, 2025]
| model                                         |   logloss |    brier |      auc |       ece |   worst_fold_logloss |
|:----------------------------------------------|----------:|---------:|---------:|----------:|---------------------:|
| catboost:{"depth": 6, "iters": 300, "l2": 10} |  0.483343 | 0.153862 | 0.734597 | 0.0272871 |             0.539436 |
| catboost:{"depth": 4, "iters": 300, "l2": 10} |  0.484386 | 0.154528 | 0.738312 | 0.019203  |             0.540723 |
| hgb:{"depth": 4, "iters": 150, "l2": 10}      |  0.487092 | 0.155796 | 0.732789 | 0.0234098 |             0.543402 |
| catboost:{"depth": 4, "iters": 300, "l2": 3}  |  0.487328 | 0.155134 | 0.735845 | 0.0249608 |             0.542516 |
| catboost:{"depth": 6, "iters": 600, "l2": 30} |  0.488449 | 0.155641 | 0.736507 | 0.0346025 |             0.547042 |
| hgb:{"depth": 3, "iters": 200, "l2": 1}       |  0.488464 | 0.156126 | 0.732736 | 0.0235087 |             0.534097 |
| logit_simple                                  |  0.508895 | 0.165896 | 0.733333 | 0.0425613 |             0.578196 |
| logit_full                                    |  0.544926 | 0.180633 | 0.706692 | 0.0935407 |             0.950705 |
| base_rate                                     |  0.588445 | 0.19924  | 0.423045 | 0.0100957 |             0.699536 |

### Untouched 2026 auction
|              |   logloss |   brier |    auc |    ece |   n |   sold_rate |
|:-------------|----------:|--------:|-------:|-------:|----:|------------:|
| base_rate    |    0.5332 |  0.1739 | 0.5    | 0.0548 | 352 |      0.2188 |
| logit_simple |    0.513  |  0.1676 | 0.6389 | 0.0718 | 352 |      0.2188 |
| logit_full   |    0.524  |  0.1711 | 0.6493 | 0.0791 | 352 |      0.2188 |
| catboost     |    0.5091 |  0.1631 | 0.6649 | 0.0545 | 352 |      0.2188 |
| hgb          |    0.5024 |  0.1614 | 0.6581 | 0.0632 | 352 |      0.2188 |

Chosen configs: catboost {'depth': 6, 'iters': 300, 'l2': 10}, hgb {'depth': 4, 'iters': 150, 'l2': 10}. AUC for the base-rate row is by definition 0.5.

### Calibration of the chosen CatBoost classifier (pooled CV predictions)
| bin           |    n |   predicted |   actual |
|:--------------|-----:|------------:|---------:|
| (-0.001, 0.1] |  213 |       0.082 |    0.155 |
| (0.1, 0.2]    | 1940 |       0.147 |    0.158 |
| (0.2, 0.3]    |  191 |       0.246 |    0.309 |
| (0.3, 0.4]    |  144 |       0.351 |    0.361 |
| (0.4, 0.5]    |  106 |       0.446 |    0.368 |
| (0.5, 0.6]    |   81 |       0.544 |    0.444 |
| (0.6, 0.8]    |  159 |       0.706 |    0.642 |
| (0.8, 1.0]    |  239 |       0.894 |    0.866 |

### Where it works and where it does not (CV)
| segment                   |    n |   sold_rate |   mean_pred |   auc |
|:--------------------------|-----:|------------:|------------:|------:|
| has IPL history: no       | 1996 |       0.161 |       0.153 | 0.546 |
| has IPL history: yes      | 1077 |       0.477 |       0.475 | 0.785 |
| overseas: Indian          | 1933 |       0.277 |       0.257 | 0.729 |
| overseas: overseas        | 1140 |       0.263 |       0.281 | 0.742 |
| inferred role: allrounder |  301 |       0.535 |       0.518 | 0.797 |
| inferred role: batter     |  241 |       0.548 |       0.564 | 0.796 |
| inferred role: bowler     |  383 |       0.475 |       0.455 | 0.78  |
| inferred role: limited    |  152 |       0.257 |       0.301 | 0.624 |
| inferred role: no_history | 1996 |       0.161 |       0.153 | 0.546 |

### Robustness: restrict to players known to have reached the hammer
| subset                                           |    n |   sold_rate |   auc |   logloss |
|:-------------------------------------------------|-----:|------------:|------:|----------:|
| full list (primary)                              | 3073 |       0.272 | 0.735 |     0.483 |
| sold + unsold players known to be called ('yes') | 1061 |       0.787 | 0.713 |     0.931 |
Only some auctions say who was called, so this subset is smaller and tilted toward those years; it is a sanity check, not a second model.

### Sold share by auction: actual vs predicted
|   season |   n |   actual_sold |   predicted_sold |
|---------:|----:|--------------:|-----------------:|
|     2017 | 354 |         0.186 |            0.193 |
|     2018 | 578 |         0.292 |            0.272 |
|     2020 | 333 |         0.186 |            0.218 |
|     2022 | 590 |         0.346 |            0.251 |
|     2023 | 406 |         0.197 |            0.221 |
|     2024 | 333 |         0.216 |            0.211 |
|     2025 | 479 |         0.38  |            0.443 |

### What the sale model leans on (top 10 by CatBoost importance)
|                      |   importance |
|:---------------------|-------------:|
| log_base             |          7   |
| prev_log_price       |          5.9 |
| n_prev_auctions      |          5.7 |
| overseas             |          5.6 |
| y1_matches           |          5.4 |
| pool_n               |          4.3 |
| days_since_last_ipl  |          3.6 |
| pool_pct_impact_role |          3.6 |
| y3_matches           |          3   |
| prev_sold_flag       |          2.9 |

## 2. How much does a sold player fetch? (conditional price)

Population: all 1634 sold players with a price and base price, 2008-2026. Target either log(price) ("level") or log(price/base) ("ratio"). Errors are in crore (2008-13 dollar prices converted at the stated rate). `mae_pct_of_season_spend` is the average error as a share of that auction's total spend (there are no verified team purses in the files, so spend is the only budget-scale available).

### Cross-validation, tests on 2013-2025
| model                                               |   mae_cr |   mae_log |   rmse_log |   median_ape |   mae_pct_of_season_spend |
|:----------------------------------------------------|---------:|----------:|-----------:|-------------:|--------------------------:|
| catboost|ratio|{"depth": 6, "iters": 400, "l2": 10} |    1.416 |     0.727 |      0.901 |        0.679 |                     0.636 |
| hgb|ratio|{"depth": 3, "iters": 200, "l2": 1}       |    1.434 |     0.732 |      0.91  |        0.686 |                     0.64  |
| hgb|ratio|{"depth": 4, "iters": 150, "l2": 10}      |    1.437 |     0.732 |      0.909 |        0.69  |                     0.645 |
| hgb|level|{"depth": 3, "iters": 200, "l2": 1}       |    1.427 |     0.733 |      0.911 |        0.687 |                     0.637 |
| catboost|ratio|{"depth": 4, "iters": 300, "l2": 10} |    1.428 |     0.735 |      0.904 |        0.705 |                     0.642 |
| catboost|ratio|{"depth": 4, "iters": 300, "l2": 3}  |    1.432 |     0.736 |      0.906 |        0.703 |                     0.641 |
| catboost|level|{"depth": 4, "iters": 300, "l2": 10} |    1.43  |     0.742 |      0.92  |        0.678 |                     0.634 |
| catboost|level|{"depth": 4, "iters": 300, "l2": 3}  |    1.436 |     0.742 |      0.924 |        0.674 |                     0.635 |
| hgb|level|{"depth": 4, "iters": 150, "l2": 10}      |    1.439 |     0.746 |      0.922 |        0.675 |                     0.643 |
| catboost|level|{"depth": 6, "iters": 400, "l2": 10} |    1.459 |     0.756 |      0.937 |        0.682 |                     0.643 |
| ridge_full|ratio                                    |    1.491 |     0.759 |      0.953 |        0.687 |                     0.666 |
| ridge_full|level                                    |    1.491 |     0.761 |      0.956 |        0.684 |                     0.665 |
| ridge_simple|level                                  |    1.528 |     0.789 |      0.966 |        0.738 |                     0.678 |
| ridge_simple|ratio                                  |    1.532 |     0.79  |      0.965 |        0.745 |                     0.68  |
| mean_by_overseas|level                              |    1.999 |     1.2   |      1.416 |        0.864 |                     0.86  |

### Untouched 2026 auction (n = 77)
|                                |   mae_cr |   mae_log |   rmse_log |   median_ape |   mae_pct_of_season_spend |
|:-------------------------------|---------:|----------:|-----------:|-------------:|--------------------------:|
| mean_by_overseas               |    2.138 |     0.889 |      1.143 |        0.86  |                     0.993 |
| ridge_simple (role/base price) |    2.097 |     0.84  |      1.02  |        0.784 |                     0.973 |
| ridge_full                     |    2.012 |     0.8   |      0.989 |        0.813 |                     0.934 |
| hgb                            |    1.86  |     0.753 |      0.954 |        0.761 |                     0.863 |
| catboost                       |    1.867 |     0.74  |      0.961 |        0.673 |                     0.867 |

### Error by segment (chosen CatBoost, pooled CV)
| segment                      |   n |   mean_actual_cr |   mean_pred_cr |   mae_cr |   median_ape |   bias_cr |
|:-----------------------------|----:|-----------------:|---------------:|---------:|-------------:|----------:|
| price band (actual): <0.5 cr | 541 |             0.26 |           0.47 |     0.23 |         0.79 |      0.22 |
| price band (actual): 0.5-1   | 163 |             0.82 |           1.26 |     0.63 |         0.66 |      0.44 |
| price band (actual): 1-3     | 282 |             1.99 |           2.24 |     1.32 |         0.6  |      0.24 |
| price band (actual): 3-8     | 226 |             5.03 |           2.98 |     2.53 |         0.5  |     -2.06 |
| price band (actual): >8 cr   |  90 |            12.11 |           4.6  |     7.5  |         0.63 |     -7.5  |
| experience: no IPL history   | 514 |             1.16 |           0.66 |     0.88 |         0.77 |     -0.5  |
| experience: 1-29 matches     | 444 |             2.32 |           1.67 |     1.4  |         0.62 |     -0.65 |
| experience: 30-99            | 268 |             3.85 |           2.98 |     2.16 |         0.56 |     -0.87 |
| experience: 100+             |  76 |             5.26 |           3.91 |     2.52 |         0.46 |     -1.35 |
| inferred role: allrounder    | 256 |             3.92 |           2.92 |     2.19 |         0.53 |     -1.01 |
| inferred role: batter        | 191 |             3.75 |           2.78 |     2.07 |         0.57 |     -0.98 |
| inferred role: bowler        | 271 |             2.43 |           1.84 |     1.39 |         0.59 |     -0.59 |
| inferred role: limited       |  70 |             1.19 |           0.9  |     0.83 |         0.74 |     -0.29 |
| inferred role: no_history    | 514 |             1.16 |           0.66 |     0.88 |         0.77 |     -0.5  |
| nationality: Indian          | 828 |             1.84 |           1.27 |     1.09 |         0.69 |     -0.57 |
| nationality: overseas        | 474 |             3.24 |           2.38 |     1.99 |         0.65 |     -0.86 |

### Prediction intervals (nominal 80%)
|                                   |   quantile 10-90 |   conformal 80% |
|:----------------------------------|-----------------:|----------------:|
| coverage, CV folds (nominal 0.80) |            0.367 |           0.827 |
| coverage, 2026 (n=77)             |            0.364 |           0.792 |
| mean width in log points          |            1.437 |           2.137 |

A width of w log points means the upper end is exp(w) times the lower end: 4.2x for the quantile intervals and 8.5x for the conformal ones.

### What the price model leans on (top 10)
|                       |   importance |
|:----------------------|-------------:|
| y1_matches            |          8.7 |
| log_base              |          7.6 |
| overseas              |          6.8 |
| y1_bat_balls          |          4.3 |
| years_since_ipl_debut |          3.9 |
| days_since_last_ipl   |          3.6 |
| prev_log_price        |          3.6 |
| y3_matches            |          3.5 |
| pool_pct_impact_role  |          2.9 |
| career_sixes_per_ball |          2.8 |

## 3. Verdict

1. Sale probability. CatBoost beats the base rate (CV log loss 0.483 vs 0.588) and the role/base-price logistic baseline (0.509), with CV AUC 0.73. On the untouched 2026 auction the AUC is 0.66 (log loss 0.509 vs 0.533 for the base rate) on 352 listed players of whom 22% sold. With about 77 sold players one auction is a noisy test, so treat the model as a soft demand signal, not a verdict on any one player. It has almost no power for players with no IPL history (CV AUC about 0.55), which is most of the unsold pool.
2. Where the price signal comes from. Knowing only nationality gives a log error of 1.20. Adding base price, role and a year trend cuts it to 0.79. Everything the ball-by-ball data adds (IPL form, experience, earlier prices, pool context) lowers it further to 0.73, about 8% better. The match data helps but is a second-order effect next to the base price the player and agent set.
3. How wrong the prices are. The typical sold player's price is missed by about 75% (median absolute percentage error 68%). The model cannot see the stars: the 105 players who sold above Rs 8 crore (6% of all sales) were predicted at about 4.6 crore against 12.1 actual, and those 105 players account for 33% of all money ever spent in the data. Mean regression to the middle is what a squared-error model does with a heavy tail.
4. Uncertainty. A split-conformal 80% interval is honest (coverage 83% in CV, 79% in 2026) but wide: 8.5x from lower to upper end. CatBoost's own quantile intervals failed (coverage 37% against a nominal 80%), so they should not be used.
5. What it means for the simulator. A regression price is a reasonable anchor for how much a player is worth to the market, and no more. The spread and the premium a particular team pays have to come from the things the files do not contain: each team's purse and squad gaps, who is already sold, and rival duels. That is why Stage 3 (rules, purses, retained squads) comes before the bots, and why the bot layer should not pretend to be learned from data.

### Limits
- One untouched auction (2026); several folds also include the 2008-13 dollar era and mega auctions, which behave differently.
- Role is inferred from the pre-auction match record, not from a clean profile, because the supplied role field is missing mostly for unsold players (a leak).
- Syed Mushtaq Ali columns were left out: the match data covers only some years, so the same column means different things in different auctions.
- No purses, vacancies or bid logs exist in the files, so team-specific demand cannot be modelled yet.

