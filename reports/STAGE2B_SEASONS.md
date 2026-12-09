# Does a five-season track record improve the price and sale models?

Built by `src/stage2_seasons.py` and `src/stage2_models_v2.py`. Same protocol as Stage 2: expanding window, train on every auction before season t, test on season t; 2026 is only touched at the end.

New features per auction entry (only matches strictly before the auction date): IPL matches, runs, balls, sixes, dismissals, bowling balls, runs conceded and wickets for each of the five 365-day buckets before the auction (bucket 1 is the last IPL season), recency-weighted strike rate / economy / impact (weights 0.50, 0.25, 0.12, 0.08, 0.05), seasons played out of five, spread and best of season impact, last-season strike-rate trend, a missed-last-season flag, and two years of Syed Mushtaq Ali Trophy form.

## Result: no reliable gain

| | price: mean abs log error | price: rmse (log) | sale: log-loss | sale: AUC |
|---|---|---|---|---|
| old features, best CatBoost (cross-validated, 2013-2025) | 0.727 | 0.901 | 0.4833 | 0.735 |
| old + five-season features | 0.731 | 0.909 | 0.4813 | 0.744 |
| 2026 untouched test, old features | 0.740 | 0.961 | | 0.665 |
| 2026 untouched test, + five-season | 0.751 | 0.960 | | 0.654 |

The sale model gains about 0.01 AUC in cross-validation and loses about 0.01 on 2026; the price model does not improve in either. These differences are inside the noise of one season's 77 sales, so the models used by the game are unchanged. Jake Fraser-McGurk is the example: his P(sold) is 0.935 with the old features and 0.929 with the new ones. He was unsold in 2026 after a 6-match, 55-run season, and the model, which also sees that he fetched ₹9 crore in 2025, still treated him as a likely sale.

## Is the price model biased for players whose form dipped?

Out-of-fold residuals of log price (positive = the model underpredicted), 1,302 sales:

| group | n | mean residual | s.e. |
|---|---|---|---|
| everyone | 1302 | -0.01 | 0.02 |
| last-season strike rate 30+ points below the earlier seasons | 11 | +0.24 | 0.27 |
| missed the last season, had earlier IPL seasons | 209 | -0.03 | 0.05 |
| one season far above the rest | 313 | +0.05 | 0.05 |
| 20 or fewer career matches and previously sold for 5 crore or more | 25 | -0.02 | 0.18 |
| previously sold for 5 crore or more | 122 | +0.09 | 0.08 |

Nothing suggests the model overpays dipping players, so the CPU teams use the track record only as a small design-choice tilt (`src/sim/form.py`), not as a fitted correction.

## The actual cause of the 20-crore Fraser-McGurk

My simulator multiplied each player's value by exp(0.35 x logit(P(sold)) above the pool average), a demand shift I chose by hand. History says the price of a player who does sell hardly depends on how likely he was to sell: regressing the out-of-fold price residual on out-of-fold logit P(sold) over 834 sales gives a slope of 0.04 (s.e. about 0.02). Likely sellers were therefore about four times too expensive. The setting is now `bots.DELTA = 0.05`.

| demand shift | total (cr) | top price (cr) | median (lakh) | per-team spend error (cr) | Fraser-McGurk mean sale price (cr) |
|---|---|---|---|---|---|
| 0.35 (old) | 220.0 | 25.5 | 73 | 1.09 | 19.9 |
| 0.15 | 214.4 | 21.4 | 85 | 0.93 | 15.3 |
| 0.05 (now) | 205.9 | 19.1 | 91 | 1.60 | 12.8 |

40 seeded auctions each. Real 2026: total 215.4, top price 25.2, median 100 lakh. The lower setting fixes the median and the spread of prices (standard deviation of log price 1.25 against a real 1.27), at the cost of a flatter top end and about 4% lower total spend. I kept the history-based value rather than the one that fits 2026 best.
