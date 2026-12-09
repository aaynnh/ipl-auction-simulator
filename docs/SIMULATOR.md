# Auction simulator (engine + CPU teams), stage 3a

Run from the project root (needs only the Python standard library for the simulator itself):

    python -m src.sim.report 150        # 150 seeded auctions per row -> reports/SIM_VALIDATION_2026.md (about 3 minutes)
    python -m pytest tests -q           # engine, bot and scenario invariants

Layout
- `src/sim/engine.py`    integer-lakh money, increment ladder, squad / overseas / purse / minimum-squad reserve checks, ascending lots, unsold recall. Controllers (bots or a future human) cannot bypass `Auction.legal`.
- `src/sim/bots.py`      ten CPU teams: model price, demand shift from P(sold), shared heavy-tailed hype, private disagreement, role need, purse per open slot, market heat learned from sold prices, four personas.
- `src/sim/scenario.py`  loads `scenarios/ipl2026/` (verified purses, squads, overseas slots, rules; pool with model prices).
- `src/sim/validate.py`, `report.py`  scoring against the real 2026 auction.
- `src/prep/prep_scenario_2026.py`  builds the scenario files from the Stage 2 models and the verified team data.

Assumptions you should know about: the nomination order is assumed; the increment ladder is inferred; some squad roles are inferred; there is no wicketkeeper flag; bots have no team-specific tastes yet.

## Play it

    python -m src.sim.play --team RCB --seed 7

You bid for one of the ten franchises against nine CPU teams in the 2026 mini-auction, with the real purses and squads. Keys at each prompt: Enter = pass, `b` = bid the price shown, `m 12.5` = bid automatically up to 12.5 crore, `s` = skip to the next big player, `x` = pass on everyone from now on. The same `--seed` replays the same room. At the end you see every team's result, your buys against the model's value, and what your franchise really did. Add `--no-hints` to hide the model estimate, `--log file.json` to save the lot-by-lot record.

CPU settings in play mode are row E of `reports/SIM_VALIDATION_2026.md` (see the update below). Franchise tastes were tested and left off (`reports/TASTES_2026.md`).

## Update: phased auction, formats and the browser game

**Open `dist/ipl_auction_room.html` in a browser** to play. It is one file (engine, data and interface together) and needs no server. Pick a franchise, bid with the button (or Space), pass with P. The clock starts at 10 seconds (selectable: 10, 15, 20, 30) and resets to that value after every bid; going once at two thirds, going twice at five sixths. Lots below your skip level are sold in the background; star a player to always see his lot. Nomination rounds open a picker for you; CPU teams nominate too.

**Formats** live in `config/auction_formats.json`, one entry per season:
- `presets`: opening set sequences. `mega_2025_opening` (M1, M2, BA1 ... USP1, then BA2 ... USP2) and `mini_2026_opening` (BA1 ... USP1). They are opening sequences only, not full schedules.
- A season names its catalogue, preset, what follows the preset (`then`), the order inside a set (`within`, default a seeded shuffle because the live order is not public) and its list of accelerated / recall rounds (`source`, `per_team`, `fill_floor`). 2025 is preset-only until its catalogue is imported (`playable: false`).
- Each lot stores catalogue set number, set code, list number, nomination sequence (`seq`), phase and nominators separately. List numbers are never treated as the live order.

**Catalogue**: `catalogue/ipl2026_catalogue.csv` is built by `src/prep/build_catalogue.py` from the official list (`ipl2026_list_raw.txt`). `src/prep/export_web.py` writes `web/data.json`; `src/prep/build_ui.py` assembles the HTML into `dist/`.

**CPU behaviour added**: hot / cold sale interest from P(sold) (fixes over-eager main phase), price noise that depends on price level, and lookahead (discounting when comparable players are still to come, paying more when supply is thin, holding money back for a much bigger name later). Validation: `reports/SIM_VALIDATION_2026.md`.

**Terminal version**: `python3 -m src.sim.play --team DC` now uses the same phased engine.

**Tests**: `IPL_ZIP=<path to the auction zip> python3 -m pytest tests -q` (44 tests); `node web/parity.js 60` checks the browser engine against the Python one (0 invariant violations).

**Logos**: crests are original monograms, not the official logos. Team names and colour codes identify the franchises.

## Update 2: track records, and a bug in my valuation

- **Five-season track record.** `src/stage2_seasons.py` builds season-by-season IPL records (and two years of Syed Mushtaq Ali Trophy form) for every auction entry, using only matches before the auction. They show on every lot as a bar chart (batting or bowling, with a short read-out such as "missed last season" or "one big season"), and in a dossier you open by clicking a player's name.
- **Do they improve the price model?** No: `reports/STAGE2B_SEASONS.md` shows no reliable gain and no bias against players whose form dipped, so the Stage 2 models are unchanged.
- **CPU judgement.** `src/sim/form.py` turns the record into one number (last season against the earlier ones; missed season counts as negative). Each CPU team applies a small tilt, largest for value-minded teams and smallest for star-minded ones (`Knobs.form`, persona `formw`). It is a design choice, not a fitted effect.
- **The bug.** My demand shift for likely sellers (0.35) inflated them about four times over; Fraser-McGurk averaged ₹19.9 cr. History supports about 0.04, so `bots.DELTA` is now 0.05 (Fraser-McGurk about ₹12.8 cr in the simulator, model price ₹7.5 cr). Numbers are in `reports/STAGE2B_SEASONS.md` and the last rows of `reports/SIM_VALIDATION_2026.md`.
- **New in the browser game**: jump bids, a price gauge against the model range, a row of teams that can still afford the next bid, live commentary, gavel and confetti on each sale, optional sound, a squad tracker, and a squad grade at the end.
