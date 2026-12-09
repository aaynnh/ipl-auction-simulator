# IPL Auction Simulator

Predicts what IPL players will sell for, then lets you run the auction yourself. Bid for a franchise against nine CPU teams using the real 2026 purses and squads.

**Play it:** download [`dist/ipl_auction_room.html`](dist/ipl_auction_room.html) and open it in a browser. It's a single file with no server needed.

## What's inside

**1. Data audit and canonical tables.** Cleans 2008–2026 IPL auction records and links them to match data. It handles misspelt player IDs, franchise renames and players the source failed to link.

**2. Price models.** CatBoost models predict whether a player sells and at what price. Features are built leak-safe (only matches before each auction), and validation is chronological, so the model never sees the future.

**3. Auction engine and CPU bidders.** The engine handles money in whole lakhs, the increment ladder, squad, overseas and purse limits, and unsold recalls. Each of the ten CPU teams bids using the model price, demand, market heat, role needs and one of four personas.

**4. The browser game.** A live auction room with a bidding clock, jump bids, a price gauge against the model's range, live commentary, a squad tracker and a squad grade at the end.

## Validation

- Simulated auctions are scored against the real 2026 auction (`reports/SIM_VALIDATION_2026.md`)
- 44 tests cover the engine, the bots and the scenarios
- A parity check confirms the browser engine matches the Python one

Full details are in [`docs/SIMULATOR.md`](docs/SIMULATOR.md) and [`docs/PIPELINE.md`](docs/PIPELINE.md).

## Run it

```bash
pip install pandas catboost tabulate pytest
python -m src.sim.play --team RCB --seed 7     # play in the terminal
python -m pytest tests -q                      # run the tests
```

> Team crests in the game are original monograms, not official logos.

---
Built by [Aaynn Kaul](https://github.com/aaynnh)
