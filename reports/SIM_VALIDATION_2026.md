# Simulated 2026 mini-auction versus the real one (phased, real set list)

100 seeded headless auctions per row. Ten CPU teams start from the verified post-retention purses, squads, vacancies and overseas slots. Real 2026 prices are used only for scoring, after the runs.

## How the auction is run

- Main phase: sets in the 2026 opening order BA1, AL1, WK1, FA1, SP1, UBA1, UAL1, UWK1, UFA1, USP1 (the first ten sets of the official list; in the real auction every player of these sets was called). Inside a set the live order is not known, so it is a seeded shuffle. The list number is stored but not used as the live order.
- Then three accelerated rounds and one recall round (`config/auction_formats.json`). In each, every team nominates remaining or previously unsold players (caps 12 / 8 / 8 / 6 per team), the union is run in catalogue order, and teams with room take base-price players in the later rounds. The number of rounds and the caps are configuration choices, not published rules.
- Catalogue set number, set code, list number, nomination sequence and phase are stored separately for every lot (`Auction.lots`).
- Each player is hot (some team will pay at least the base price) or cold (none will), drawn with the sale model's P(sold). Prices of hot players come from the price model with noise that depends on the price level. The league scale K comes from a closed-economy rule using purses and slots only.
- Each team also reads the five-season track record (`src/sim/form.py`): last season against the earlier ones, with a small tilt that is largest for value-minded teams and smallest for star-minded ones. This is a design choice; the price model showed no bias on players whose form dipped.
- Bots look ahead: they discount what they pay when comparable players of the same role are still to come, pay a little more when supply is thin and they have a gap, and a team that rates a much bigger name still to come keeps part of its purse for him.

## What was tuned

Nothing in rows A to E was fitted to 2026 prices. The demand shift for likely sellers (`bots.DELTA`) is 0.05, taken from the slope of price on P(sold) in 834 sales from 2013 to 2025 (0.04, s.e. 0.02). My first guess, 0.35, made likely sellers about four times too expensive: the last row shows that version. Two settings come from 2026 behaviour I observed: every team tries to fill its squad to 25 (all 77 real slots were filled), and the accelerated and recall round structure (the real auction called all of sets 1-10 and then selected players from later sets). The noise scale comes from out-of-fold errors before 2026. Rows with K x0.9 and x1.1 show sensitivity.

## Totals, prices and phases

| run | total spend (cr) | players sold | lots called | sold in main phase (of 70) | sold in later rounds | top 1 | 10th highest | median (lakh) | sd of log price |
|---|---|---|---|---|---|---|---|---|---|
| **real 2026** | 215.4 | 77 | 156 | 33 | 44 | 25.2 | 7.0 | 100 | 1.27 |
| A anchor only | 178.9 ± 12.6 | 68.5 | 73 | 65.2 | 3.3 | 14.5 | 5.5 | 139 | 1.07 |
| B + purse per open slot | 195.1 ± 13.2 | 74.4 | 81 | 64.2 | 10.2 | 16.3 | 6.1 | 118 | 1.14 |
| C + role need, heat, personas, fill reserve | 225.7 ± 10.4 | 76.5 | 80 | 66.9 | 9.7 | 18.2 | 7.2 | 116 | 1.21 |
| D + sale interest (hot / cold from P(sold)) | 197.9 ± 14.5 | 75.7 | 107 | 39.5 | 36.3 | 18.1 | 7.0 | 90 | 1.24 |
| E + lookahead at later sets (game settings) | 202.4 ± 13.6 | 75.4 | 111 | 35.9 | 39.5 | 18.7 | 7.0 | 92 | 1.25 |
| E, K x0.9 | 191.5 ± 14.2 | 75.6 | 111 | 36.2 | 39.4 | 17.4 | 6.6 | 89 | 1.23 |
| E, K x1.1 | 211.5 ± 12.7 | 75.0 | 110 | 35.7 | 39.3 | 19.8 | 7.4 | 97 | 1.26 |
| E without the track-record tilt | 204.6 ± 13.2 | 75.7 | 110 | 36.7 | 39.0 | 19.0 | 7.1 | 90 | 1.25 |
| previous version: demand shift 0.35, no tilt | 218.5 ± 8.8 | 73.5 | 108 | 37.0 | 36.5 | 24.9 | 7.9 | 71 | 1.35 |

## Who sold, how much, who bought

| run | AUC of sold-frequency vs real sold | Jaccard of sold set | log-price correlation, sim / model price (same 77 players) | per-team spend error (cr) | buyer matches real |
|---|---|---|---|---|---|
| baseline (model P(sold), model price, spend proportional to purse) | 0.665 | 0.232 | - / 0.66 | 2.02 | 0.10 (chance) |
| A anchor only | 0.683 | 0.277 | 0.68 / 0.66 | 5.05 | 0.15 |
| B + purse per open slot | 0.650 | 0.266 | 0.68 / 0.66 | 3.16 | 0.12 |
| C + role need, heat, personas, fill reserve | 0.751 | 0.330 | 0.67 / 0.66 | 1.67 | 0.11 |
| D + sale interest (hot / cold from P(sold)) | 0.753 | 0.273 | 0.65 / 0.66 | 2.10 | 0.14 |
| E + lookahead at later sets (game settings) | 0.769 | 0.285 | 0.64 / 0.66 | 1.74 | 0.13 |
| E, K x0.9 | 0.785 | 0.293 | 0.65 / 0.66 | 2.43 | 0.14 |
| E, K x1.1 | 0.754 | 0.277 | 0.64 / 0.66 | 1.43 | 0.13 |
| E without the track-record tilt | 0.777 | 0.285 | 0.64 / 0.66 | 1.62 | 0.13 |
| previous version: demand shift 0.35, no tilt | 0.774 | 0.316 | 0.63 / 0.66 | 1.07 | 0.13 |

With 77 real sales the standard error is about 0.03 for AUC and larger for the correlations, so differences between neighbouring rows are mostly noise. The sold-set overlap and buyer identity are not predicted better than the baselines.

## Per-team spend (cr), game settings (row E)

| team | purse | real spend | simulated spend |
|---|---|---|---|
| CSK | 43.4 | 41.0 | 37.8 |
| DC | 21.8 | 21.4 | 19.6 |
| GT | 12.9 | 10.9 | 10.0 |
| KKR | 64.3 | 63.9 | 58.1 |
| LSG | 22.9 | 18.4 | 19.4 |
| MI | 2.8 | 2.2 | 2.4 |
| PBKS | 11.5 | 8.0 | 8.4 |
| RCB | 16.4 | 16.1 | 13.7 |
| RR | 16.1 | 13.4 | 12.3 |
| SRH | 25.5 | 20.1 | 20.6 |
