# Best-time agent

Finds the best time to post on Instagram for each day of the week and writes the posting
schedule the publisher follows.

**Output:** `config/posting_schedule.json`, one time (IST) per weekday for each format:

```json
"Mon": {"carousel": "20:30", "reel": "18:30", "long": "22:30"}
```

`carousel` = carousel posts (+ their Story), `reel` = Shorts/Reels (the YouTube Short goes out at
the same time), `long` = long YouTube videos (only matters on their posting day, Saturday).

## How it decides

It blends three signals, weighted by how much real data exists:

| Signal | Source | Weight |
|---|---|---|
| When your followers are online | Instagram `online_followers` insight, last 30 days | 45% once you have **100+ followers** (Instagram gives nothing before that) |
| How your own posts did by posting hour | Your last 60 days of posts: saves and shares ×3, comments ×2, likes, reach | grows from 0 to 45% as you reach 20 posts |
| Starting assumption | Indian travel audience: evening peak around 20:00–21:30 IST, lunch bump, weekend late morning | whatever is left: 100% for a new account, 10% once data is in |

Rules on top: times stay between 08:00 and 22:30 IST, and a day's carousel and Reel are at
least 2 hours apart so they don't compete. Settings: `best_time` in `config/brand.yaml`.

## When it runs

- **Automatically every Sunday** in the *Weekly insights (collect)* workflow, after the
  Instagram stats are pulled. The new schedule is committed and used from that day.
- **By hand:** `python agents/best_time/agent.py` (needs `IG_USER_ID`, `IG_ACCESS_TOKEN`), or
  `--dry-run` to print without saving. `python run.py schedule` shows the current schedule.

## How posting follows it

*Daily publish* runs every 30 minutes from 07:00 to 23:30 IST. Each run checks
`python run.py publish-window`: a format is due from its slot time for 2.5 hours, unless one
already went out that day. Only then does it sync the Sheet and post. A manual **Run workflow**
ignores the times and posts whatever is approved and due now. Only one publisher runs at a time.

Approve before the slot: an item approved after its window has passed goes out at the next day's
slot (or run the workflow by hand).

## Limits

- Until the account has 100 followers and some posts, the schedule is the starting assumption.
- Instagram reports `online_followers` hours in Pacific time (converted to IST here; setting
  `online_followers_tz`), and only for the last 30 days.
- GitHub's scheduler can start runs 5–30 minutes late.
