# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/qingwaUU/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/qingwaUU/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A program that reads one snapshot of Roblox game records and writes a ranked
shortlist (at most 10) of the games under 25,000 total visits most likely to
pass 100,000 visits within the 30 days after the snapshot.

## Run

```sh
python3 main.py <input.json> <output.json>
```

Under the grader it takes no arguments: it reads the single `<id>.in` file
from `MAKEFUN_INPUT_DIR` (`/input`) and writes `<id>.out` to
`MAKEFUN_OUTPUT_DIR` (`/output`).

## Method

Each eligible game is scored from its 14 daily visit counts alone (names,
creators and ids carry no signal):

1. **Smooth exponential growth.** A 3-day rolling mean of daily visits is
   fit with a log-linear trend over the days since release. Breakouts grow
   smoothly and exponentially; one-day spikes (huge fit residual) and flat
   high levels (no slope) do not break out.
2. **Staying power.** The favorites share and average session length
   multiply the score, and games 14–59 days old score highest (games 60+
   days old effectively never break out in the practice data).
3. **30-day projection.** The fitted trend, with daily growth capped, is
   projected 30 days forward. Only games projected past 100,000 visits
   (with margin) are listed at all.
4. **Week kind.** The platform's drift, measured from the established games'
   total daily visits, sets the bar: in a down-drift week almost nothing
   breaks out, so the bar is raised sharply and the program can answer with
   an empty list (worth full marks on a no-breakout week, zero for any pick);
   in a strongly up-drift (viral) week the bar is lowered and up to 10 picks
   are listed.

Deterministic, standard library only, no network. Runs in well under a
second on a 340-game snapshot.

## Local verification

Against the kit's 13 public examples (12 practice snapshots + the brief's
example), scored with the kit's own checker at a 0.4 bar, this entry passes
all 13 (100/100 dev points): every breakout week scores 0.45–0.79 and every
no-breakout week is answered with an empty list.

## License

MIT — see `LICENSE`.
