# Franchise tastes from 2022-2025 auctions: no detectable gain

Tastes (role mix, overseas share, star-chasing relative to the league, shrunk toward zero) were estimated from 2022-2025 auctions only (`src/prep/build_tastes.py`, `config/team_tastes.csv`) and applied as a multiplier exp(strength x tilt) on each team's ceiling price. Setup: full run with all teams filling to 25, 100 seeds, real 2026 used only for scoring.

| taste strength | buyer matches real | per-team spend MAE (cr) | AUC | total spend (cr) |
|---|---|---|---|---|
| 0 (off) | 0.145 | 1.56 | 0.719 | 226.4 |
| 1 | 0.129 | 1.70 | 0.708 | 222.0 |
| 2 | 0.155 | 2.59 | 0.704 | 213.1 |
| 4 | 0.165 | 3.54 | 0.717 | 205.4 |
| 8 | 0.179 | 4.54 | 0.741 | 199.6 |

Reading: buyer agreement moves from 0.145 to at most 0.18 (chance is 0.10) while per-team spend gets steadily worse, so tastes are left off (`Knobs.taste = 0`). Purchase shares from four auctions are a weak description of what a franchise wants in a particular year; squad gaps and purse matter more, and the bots already model those.
