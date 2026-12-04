"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of game records (JSON: {"snapshot_date": ..., "games": [...]})
from the case input file and writes {"ranked": [...]} with at most 10 eligible
game ids (total visits under 25,000) most likely to pass 100,000 visits within
the 30 days after the snapshot, likeliest first.

Method (fitted on the kit's 12 public practice snapshots, which carry the true
30-day outcomes; the program itself reads only the snapshot it is given):

- For each game, smooth the 14 daily visit counts with a 3-day rolling mean
  and fit a log-linear trend over the days since release. A breakout candidate
  is a game whose daily visits grow smoothly and exponentially (high slope,
  low fit residual), not a game carried by a single spike day (huge residual)
  or a flat high level with no growth.
- Growth alone is not enough: the fit is combined with staying-power signals
  (share of visits that became favorites, average session length) and with
  age (games 14-59 days old break out most; games 60+ days old effectively
  never do in the practice data), plus a level term (a base of roughly
  300-2000 daily visits is needed to plausibly reach 100k in 30 days).
- The fitted trend is projected 30 days forward (daily growth capped) to get
  a projected visit total. Only games projected past 100k (with margin) are
  listed at all.
- The whole platform's drift is measured from the established games
  (25,000+ visits): in a week where the platform drifts down, almost nothing
  breaks out, so the bar for listing anything is raised sharply (this is what
  lets the program answer with an empty list on a week where nothing breaks
  out, which scores 1 there and 0 for any pick). In a week where the platform
  drifts strongly up, the bar is lowered and up to 10 picks are listed.

Deterministic: no randomness, no network, no input besides the snapshot.
Runs in well under a second on a 340-game snapshot (2-second cap).
"""

import json
import math
import os
import sys

# Tuned constants (see module docstring for what each one does).
SLOPE_SCALE = 0.12      # saturating scale for the log-linear growth slope
RESID_SCALE = 0.15      # scale for the smoothness (fit-residual) term
SLOPE_CAP = 0.12        # max daily log-growth used in the 30-day projection
BASE_THRESHOLD = 0.08   # minimum composite score for a game to be listed
BASE_PROJ_MIN = 130000  # minimum projected total visits for a game to be listed
MAX_PICKS = 10
ELIGIBLE_VISITS = 25000
BREAKOUT_VISITS = 100000
FORECAST_DAYS = 30


def rolling_means(daily, width=3):
    """Trailing rolling mean; smooths single-day noise and spikes."""
    out = []
    for i in range(len(daily)):
        lo = max(0, i - width + 1)
        out.append(sum(daily[lo:i + 1]) / (i + 1 - lo))
    return out


def fit_trend(game):
    """Log-linear fit of the smoothed daily visits since release.

    Returns (level, slope, residual): level is the fitted daily visits on the
    last day, slope the daily log-growth, residual the root-mean-square
    residual of the log fit (low = smooth exponential growth, high = spiky
    or erratic series). Games with too few non-zero days get slope 0 and a
    huge residual, so they never rank.
    """
    daily = game["daily_visits"]
    n = len(daily)
    smoothed = rolling_means(daily)
    start = max(0, 14 - game["days_since_release"])
    if start >= n:
        start = 0
    pts = [(i, math.log(smoothed[i] + 1.0))
           for i in range(start, n) if smoothed[i] > 0]
    if len(pts) < 4:
        level = sum(daily[-3:]) / 3.0 if daily else 0.0
        return level, 0.0, 9.9
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    m = len(pts)
    mx = sum(xs) / m
    my = sum(ys) / m
    den = sum((x - mx) ** 2 for x in xs)
    slope = (sum((x - mx) * (y - my) for x, y in pts) / den) if den else 0.0
    intercept = my - slope * mx
    resid = math.sqrt(
        sum((y - (intercept + slope * x)) ** 2 for x, y in pts) / m)
    level = math.exp(intercept + slope * (n - 1)) - 1.0
    return level, slope, resid


def age_factor(age):
    """Staying-power window: mid-age games break out; old games do not."""
    if 14 <= age < 60:
        return 1.0
    if 7 <= age < 14:
        return 0.6
    if age < 7:
        return 0.4
    return 0.05


def quality_factor(game):
    """Favorites share and session length signal staying power."""
    fav = game["favorites"] / max(1, game["visits"])
    sess = game["avg_session_min"]
    return ((0.5 + min(fav, 0.10) / 0.10)
            * (0.7 + min(sess, 20.0) / 20.0 * 0.6))


def score_game(game):
    """Return (composite, projected_total) for one eligible game."""
    level, slope, resid = fit_trend(game)
    slope_score = 1.0 - math.exp(-max(0.0, slope) / SLOPE_SCALE)
    resid_score = math.exp(-resid / RESID_SCALE)
    age = age_factor(game["days_since_release"])
    quality = quality_factor(game)
    level_score = min(level, 2000.0) / 2000.0
    if level > 2500.0:
        level_score *= 0.3
    composite = slope_score * resid_score * age * quality * level_score
    capped = max(0.0, min(slope, SLOPE_CAP))
    future = level * sum(math.exp(capped * t)
                         for t in range(1, FORECAST_DAYS + 1))
    # Note: the quality factor shapes the ranking score only, never the
    # projection itself. Multiplying the projection by quality lets
    # high-favorite games with a modest trend clear the bar on paper and
    # push true breakouts down the list (verified: p01 fell 0.61 -> 0.39).
    projected = game["visits"] + future
    return composite, projected


def platform_drift(games):
    """Log-linear slope of the established games' total daily visits.

    Positive in viral weeks, near zero in normal weeks, negative in weeks
    where nothing breaks out. Returns 0 when there are no established games.
    """
    totals = None
    for game in games:
        if game["visits"] >= ELIGIBLE_VISITS:
            daily = game["daily_visits"]
            if totals is None:
                totals = [0] * len(daily)
            for i, v in enumerate(daily):
                totals[i] += v
    if not totals:
        return 0.0
    ys = [math.log(v + 1.0) for v in totals]
    n = len(totals)
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    den = sum((i - mx) ** 2 for i in range(n))
    if not den:
        return 0.0
    return sum((i - mx) * (y - my) for i, y in enumerate(ys)) / den


def rank(snapshot):
    """Return the ranked list of game ids for one snapshot."""
    games = snapshot.get("games", [])
    drift = platform_drift(games)
    # Week-kind gate: the platform's drift sets the listing bar. In a
    # down-drift week almost nothing breaks out, so the bar is raised sharply
    # (an empty list is the right answer there); in a strongly up-drift
    # (viral) week the bar is lowered so up to 10 picks are listed.
    if drift < -0.005:
        threshold, proj_min = BASE_THRESHOLD * 2.0, BASE_PROJ_MIN * 1.5
    elif drift < 0.01:
        threshold, proj_min = BASE_THRESHOLD * 1.3, BASE_PROJ_MIN * 1.15
    elif drift > 0.025:
        threshold, proj_min = BASE_THRESHOLD * 0.7, BASE_PROJ_MIN * 0.85
    else:
        threshold, proj_min = BASE_THRESHOLD, BASE_PROJ_MIN
    candidates = []
    for game in games:
        if game["visits"] >= ELIGIBLE_VISITS:
            continue
        composite, projected = score_game(game)
        if projected < proj_min:
            continue
        candidates.append((composite, game["id"]))
    candidates.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [gid for composite, gid in candidates
            if composite >= threshold][:MAX_PICKS]


def locate_io(argv):
    """Find (input_path, output_path).

    Grading: argv is empty and the mounts are named by MAKEFUN_INPUT_DIR /
    MAKEFUN_OUTPUT_DIR (defaulting to /input and /output); exactly one
    <id>.in file is mounted. Local runs: `main.py <input> <output>`.
    """
    if len(argv) >= 3:
        return argv[1], argv[2]
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    ins = sorted(f for f in os.listdir(input_dir) if f.endswith(".in"))
    if not ins:
        return None, None
    case_id = ins[0][:-3]
    return (os.path.join(input_dir, ins[0]),
            os.path.join(output_dir, case_id + ".out"))


def main(argv):
    in_path, out_path = locate_io(argv)
    ranked = []
    try:
        if in_path is None:
            raw = sys.stdin.read()
        else:
            with open(in_path, "r", encoding="utf-8") as fh:
                raw = fh.read()
        snapshot = json.loads(raw)
        ranked = rank(snapshot)
    except Exception:
        ranked = []
    answer = json.dumps({"ranked": ranked}) + "\n"
    if out_path is None:
        sys.stdout.write(answer)
    else:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(answer)


if __name__ == "__main__":
    main(sys.argv)
