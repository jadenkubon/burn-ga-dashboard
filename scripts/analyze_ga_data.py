#!/usr/bin/env python3
"""Summarize a Google Analytics 4 "Pages and screens" CSV export.

The Google Analytics 4 UI can export the "Pages and screens" report as a CSV.
The file that GA produces mixes comment metadata (lines starting with "#") with
CSV-formatted data.  This script filters out the metadata lines, parses the
resulting table, and prints a quick summary that highlights high-performing
pages.

Example usage:
    python scripts/analyze_ga_data.py 'Pages_and_screens_Page_path_and_screen_class (25).csv'
"""

from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional
import textwrap

COLUMN_MAP: Dict[str, str] = {
    "Page title and screen class": "page_title",
    "Landing page + query string": "landing_page",
    "Views": "views",
    "Sessions": "sessions",
    "Total users": "total_users",
    "Active users": "active_users",
    "Bounce rate": "bounce_rate",
    "Engaged sessions": "engaged_sessions",
    "Average engagement time per session": "avg_engagement_time",
    "Views per active user": "views_per_active_user",
    "Sessions per active user": "sessions_per_active_user",
    "Event count": "event_count",
    "Engagement rate": "engagement_rate",
}

SUM_COLUMNS = {
    "views",
    "sessions",
    "total_users",
    "active_users",
    "engaged_sessions",
    "event_count",
}


def iter_data_lines(path: Path) -> Iterator[str]:
    """Yield the CSV data lines, skipping GA's comment metadata."""

    with path.open("r", encoding="utf-8", newline="") as handle:
        for line in handle:
            if not line.strip():
                continue
            if line.lstrip().startswith("#"):
                continue
            yield line


def parse_numeric(value: str) -> Optional[float]:
    """Convert a CSV field to a float, returning ``None`` if it is blank."""

    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    # GA exports already use ``.`` as the decimal separator and do not include
    # thousands separators, so we can parse directly.
    try:
        return float(stripped)
    except ValueError:
        return None


def load_rows(path: Path) -> List[Dict[str, Optional[float]]]:
    """Load the CSV rows into a list of dictionaries with numeric values."""

    reader = csv.DictReader(iter_data_lines(path))
    rows: List[Dict[str, Optional[float]]] = []
    for csv_row in reader:
        parsed: Dict[str, Optional[float]] = {}
        # Store the page metadata as-is.
        parsed["page_title"] = csv_row.get("Page title and screen class", "").strip()
        parsed["landing_page"] = csv_row.get("Landing page + query string", "").strip()

        for csv_col, key in COLUMN_MAP.items():
            if key in {"page_title", "landing_page"}:
                continue
            parsed[key] = parse_numeric(csv_row.get(csv_col, ""))
        rows.append(parsed)
    return rows


def safe_mean(values: Iterable[Optional[float]]) -> Optional[float]:
    numeric = [value for value in values if value is not None]
    if not numeric:
        return None
    return statistics.mean(numeric)


def safe_median(values: Iterable[Optional[float]]) -> Optional[float]:
    numeric = [value for value in values if value is not None]
    if not numeric:
        return None
    return statistics.median(numeric)


def format_int(value: Optional[float]) -> str:
    if value is None:
        return "n/a"
    return f"{int(round(value)):,}"


def format_float(value: Optional[float], decimals: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.{decimals}f}"


def format_percent(value: Optional[float], decimals: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:,.{decimals}f}%"


def shorten(text: Optional[Any], width: int) -> str:
    value = "" if text is None else str(text)
    return textwrap.shorten(value, width=width, placeholder="…") if value else ""


def simple_formatter(func: Callable[[Optional[float]], str]) -> Callable[[Optional[Any], int], str]:
    """Wrap a single-argument formatter so it can accept a width parameter."""

    def wrapper(value: Optional[Any], _width: int) -> str:
        return func(value)  # type: ignore[arg-type]

    return wrapper


def weighted_average(
    rows: Iterable[Dict[str, Optional[float]]],
    value_key: str,
    weight_key: str,
) -> Optional[float]:
    total_weight = 0.0
    weighted_sum = 0.0
    for row in rows:
        value = row.get(value_key)
        weight = row.get(weight_key)
        if value is None or weight is None or weight <= 0:
            continue
        weighted_sum += value * weight
        total_weight += weight
    if total_weight == 0:
        return None
    return weighted_sum / total_weight


def summarize(rows: List[Dict[str, Optional[float]]], top_n: int, min_sessions: int) -> None:
    total_rows = len(rows)
    unique_titles = len({row["page_title"] for row in rows})
    unique_paths = len({row["landing_page"] for row in rows})

    sums = defaultdict(float)
    metric_lists = defaultdict(list)
    for row in rows:
        for key in SUM_COLUMNS:
            value = row.get(key)
            if value is not None:
                sums[key] += value
        for key in COLUMN_MAP.values():
            if key in {"page_title", "landing_page"}:
                continue
            metric_lists[key].append(row.get(key))

    print("Summary")
    print("-------")
    print(f"Rows analyzed            : {total_rows:,}")
    print(f"Unique page titles       : {unique_titles:,}")
    print(f"Unique landing paths     : {unique_paths:,}")
    print(f"Total views              : {format_int(sums['views'])}")
    print(f"Total sessions           : {format_int(sums['sessions'])}")
    print(f"Total engaged sessions   : {format_int(sums['engaged_sessions'])}")
    print(f"Total active users       : {format_int(sums['active_users'])}")

    avg_engagement = safe_mean(metric_lists["engagement_rate"])
    weighted_engagement = weighted_average(rows, "engagement_rate", "sessions")
    median_bounce = safe_median(metric_lists["bounce_rate"])
    weighted_bounce = weighted_average(rows, "bounce_rate", "sessions")
    avg_engagement_time = safe_mean(metric_lists["avg_engagement_time"])

    print(f"Average engagement rate        : {format_percent(avg_engagement)}")
    print(
        f"Session-weighted engagement rate : {format_percent(weighted_engagement)}"
    )
    print(f"Median bounce rate             : {format_percent(median_bounce)}")
    print(
        f"Session-weighted bounce rate   : {format_percent(weighted_bounce)}"
    )
    print(f"Avg. engagement time (s)       : {format_float(avg_engagement_time)}")

    print_rankings(
        title="Top pages by views",
        rows=sorted(
            (row for row in rows if row.get("views") is not None),
            key=lambda row: row.get("views", 0),
            reverse=True,
        )[:top_n],
        columns=[
            ("Page title", "page_title", "<", 50, shorten),
            ("Landing page", "landing_page", "<", 35, shorten),
            ("Views", "views", ">", 12, simple_formatter(format_int)),
            ("Sessions", "sessions", ">", 12, simple_formatter(format_int)),
            ("Engagement", "engagement_rate", ">", 11, simple_formatter(format_percent)),
            ("Bounce", "bounce_rate", ">", 9, simple_formatter(format_percent)),
        ],
    )

    eligible_sessions = [
        row for row in rows if (row.get("sessions") or 0) >= min_sessions
    ]

    print_rankings(
        title=f"Highest engagement rate (sessions ≥ {min_sessions:,})",
        rows=sorted(
            (row for row in eligible_sessions if row.get("engagement_rate") is not None),
            key=lambda row: row.get("engagement_rate", 0),
            reverse=True,
        )[:top_n],
        columns=[
            ("Page title", "page_title", "<", 50, shorten),
            ("Landing page", "landing_page", "<", 35, shorten),
            ("Engagement", "engagement_rate", ">", 11, simple_formatter(format_percent)),
            ("Sessions", "sessions", ">", 12, simple_formatter(format_int)),
            ("Views", "views", ">", 12, simple_formatter(format_int)),
            ("Bounce", "bounce_rate", ">", 9, simple_formatter(format_percent)),
        ],
    )

    print_rankings(
        title=f"Lowest bounce rate (sessions ≥ {min_sessions:,})",
        rows=sorted(
            (row for row in eligible_sessions if row.get("bounce_rate") is not None),
            key=lambda row: row.get("bounce_rate", 0),
        )[:top_n],
        columns=[
            ("Page title", "page_title", "<", 50, shorten),
            ("Landing page", "landing_page", "<", 35, shorten),
            ("Bounce", "bounce_rate", ">", 9, simple_formatter(format_percent)),
            ("Sessions", "sessions", ">", 12, simple_formatter(format_int)),
            ("Views", "views", ">", 12, simple_formatter(format_int)),
            ("Engagement", "engagement_rate", ">", 11, simple_formatter(format_percent)),
        ],
    )


def print_rankings(
    *,
    title: str,
    rows: List[Dict[str, Optional[float]]],
    columns: List[tuple],
) -> None:
    print()
    print(title)
    print("-" * len(title))
    if not rows:
        print("No rows match the requested filters.")
        return

    header_cells = ["Rank"] + [col[0] for col in columns]
    widths = [6] + [col[3] for col in columns]

    header = "  ".join(f"{cell:<{width}}" for cell, width in zip(header_cells, widths))
    print(header)
    print("  ".join("-" * width for width in widths))

    for index, row in enumerate(rows, 1):
        rendered = [f"{index:>4}"]
        for (_label, key, alignment, width, formatter) in columns:
            value = row.get(key)
            text = formatter(value, width)
            if alignment == ">":
                rendered.append(f"{text:>{width}}")
            else:
                rendered.append(f"{text:<{width}}")
        print("  ".join(rendered))


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Summarize a GA4 'Pages and screens' CSV export.",
    )
    parser.add_argument(
        "csv_path",
        type=Path,
        help="Path to the GA4 CSV export",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Number of rows to show in each ranking (default: 10)",
    )
    parser.add_argument(
        "--min-sessions",
        type=int,
        default=100,
        help="Minimum sessions required for rate-based rankings",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = build_argument_parser()
    args = parser.parse_args(argv)

    rows = load_rows(args.csv_path)
    if not rows:
        print("No data rows were found in the provided CSV file.")
        return

    summarize(rows, args.top, args.min_sessions)


if __name__ == "__main__":
    main()
