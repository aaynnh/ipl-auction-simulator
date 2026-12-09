"""Track-record judgement from the last five IPL seasons (bucket 1 = the season just played, 5 = four seasons earlier).

A season's impact is runs above par (1.25 runs a ball) plus bowling runs saved against 8.5 an over plus 0.2 per wicket, in hundreds.
form_index() compares the last season with the average of the earlier seasons the player actually played:
   no IPL record at all           0
   missed the last season         -0.4   (rust, injury or dropped)
   debut season / no earlier data 0
   otherwise                      clip((last - mean of earlier) / 1.5, -1, 1) * min(1, last-season matches / 8)
It is a design choice, not a fitted quantity: in 13 past auctions the price model showed no bias for players whose form dipped
(see reports/STAGE2B_SEASONS.md), so the CPU teams use it only as a small, persona-dependent tilt (Knobs.form).
"""
from __future__ import annotations


def impact(runs, balls, bowl_balls, runs_conceded, wickets):
    return (runs - 1.25 * balls) / 100 + (bowl_balls * 8.5 / 6 - runs_conceded) / 100 + 0.2 * wickets


def form_index(seasons) -> float:
    """seasons: five rows, newest first: [year, matches, runs, balls, sixes, bowl balls, runs conceded, wickets, dismissals]."""
    if not seasons or sum(s[1] for s in seasons) == 0: return 0.0
    last = seasons[0]
    if last[1] == 0: return -0.4
    earlier = [impact(s[2], s[3], s[5], s[6], s[7]) for s in seasons[1:] if s[1] > 0]
    if not earlier: return 0.0
    d = impact(last[2], last[3], last[5], last[6], last[7]) - sum(earlier) / len(earlier)
    return max(-1.0, min(1.0, d / 1.5)) * min(1.0, last[1] / 8)


def seasons_from_row(r, first_year=2025):
    out = []
    for k in range(1, 6):
        g = lambda c: int(float(r[f'ipl{k}_{c}']))
        out.append([first_year - k + 1, g('matches'), g('bat_runs'), g('bat_balls'), g('sixes'), g('bowl_balls'), g('bowl_runs'), g('wickets'), g('bat_outs')])
    return out
