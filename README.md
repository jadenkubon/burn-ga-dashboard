# Burn GA Dashboard

This repository contains a Google Analytics 4 "Pages and screens" export and a
small utility script for exploring the data from the command line.

## CSV export

The file `Pages_and_screens_Page_path_and_screen_class (25).csv` is the raw
export pulled from GA4.  The first few lines are comment metadata (prefixed with
`#`) and the remaining lines contain the tabular data.

## Command-line summary script

The script at `scripts/analyze_ga_data.py` reads the export, skips the comment
metadata, and prints:

- A high-level summary that includes totals for views, sessions, and active
  users.
- Average and session-weighted engagement and bounce rates.
- Leaderboards for the top pages by views, highest engagement rates, and lowest
  bounce rates.

Run the script with Python 3.8+:

```bash
python scripts/analyze_ga_data.py "Pages_and_screens_Page_path_and_screen_class (25).csv"
```

The `--top` option controls how many rows appear in each leaderboard (default:
10) and `--min-sessions` specifies the minimum number of sessions a page must
have to appear in the engagement- and bounce-rate leaderboards.

Example:

```bash
python scripts/analyze_ga_data.py "Pages_and_screens_Page_path_and_screen_class (25).csv" --top 5 --min-sessions 250
```
