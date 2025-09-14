"""
Date and time utilities for Eclipse Backend

This module provides date parsing and manipulation utilities
used throughout the application.
"""

import re
from datetime import datetime, timedelta
from typing import Optional
from dateutil import parser as date_parser


def parse_due_text_to_ts(due_text: str) -> Optional[int]:
    """
    Parse natural language due date text into Unix timestamp.

    Args:
        due_text: Natural language date string (e.g., "next Friday", "tomorrow 5pm")

    Returns:
        Unix timestamp or None if parsing fails
    """
    if not due_text or not due_text.strip():
        return None

    try:
        # Use dateutil parser for natural language dates
        parsed_date = date_parser.parse(due_text, fuzzy=True)

        # If no time specified, assume end of day
        if parsed_date.hour == 0 and parsed_date.minute == 0:
            parsed_date = parsed_date.replace(hour=23, minute=59, second=59)

        return int(parsed_date.timestamp())
    except Exception:
        return None


def parse_relative_date(text: str, base_date: Optional[datetime] = None) -> Optional[datetime]:
    """
    Parse relative date expressions.

    Args:
        text: Date expression (e.g., "tomorrow", "next week", "in 3 days")
        base_date: Base date for relative calculations

    Returns:
        Parsed datetime or None if parsing fails
    """
    if not text:
        return None

    base_date = base_date or datetime.now()
    text_lower = text.lower().strip()

    # Common relative date patterns
    patterns = {
        r'tomorrow': lambda: base_date + timedelta(days=1),
        r'yesterday': lambda: base_date - timedelta(days=1),
        r'today': lambda: base_date,
        r'next week': lambda: base_date + timedelta(weeks=1),
        r'next month': lambda: base_date + timedelta(days=30),
        r'next year': lambda: base_date + timedelta(days=365),
        r'last week': lambda: base_date - timedelta(weeks=1),
        r'last month': lambda: base_date - timedelta(days=30),
        r'last year': lambda: base_date - timedelta(days=365),
    }

    for pattern, func in patterns.items():
        if re.search(pattern, text_lower):
            return func()

    # Handle "in X days/weeks/months" patterns
    day_match = re.search(r'in (\d+) days?', text_lower)
    if day_match:
        days = int(day_match.group(1))
        return base_date + timedelta(days=days)

    week_match = re.search(r'in (\d+) weeks?', text_lower)
    if week_match:
        weeks = int(week_match.group(1))
        return base_date + timedelta(weeks=weeks)

    month_match = re.search(r'in (\d+) months?', text_lower)
    if month_match:
        months = int(month_match.group(1))
        return base_date + timedelta(days=months * 30)

    return None


def format_datetime(dt: datetime, format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    Format datetime to string.

    Args:
        dt: Datetime to format
        format_str: Format string

    Returns:
        Formatted datetime string
    """
    return dt.strftime(format_str)


def format_timestamp(ts: int, format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    Format Unix timestamp to string.

    Args:
        ts: Unix timestamp
        format_str: Format string

    Returns:
        Formatted datetime string
    """
    dt = datetime.fromtimestamp(ts)
    return format_datetime(dt, format_str)


def is_overdue(due_ts: Optional[int], current_ts: Optional[int] = None) -> bool:
    """
    Check if a timestamp is overdue.

    Args:
        due_ts: Due timestamp
        current_ts: Current timestamp (defaults to now)

    Returns:
        True if overdue, False otherwise
    """
    if due_ts is None:
        return False

    current_ts = current_ts or int(datetime.now().timestamp())
    return due_ts < current_ts


def get_time_until_due(due_ts: Optional[int], current_ts: Optional[int] = None) -> Optional[timedelta]:
    """
    Get time until due date.

    Args:
        due_ts: Due timestamp
        current_ts: Current timestamp (defaults to now)

    Returns:
        Time delta or None if no due date
    """
    if due_ts is None:
        return None

    current_ts = current_ts or int(datetime.now().timestamp())

    if due_ts <= current_ts:
        return timedelta(seconds=0)  # Already due or overdue

    return timedelta(seconds=due_ts - current_ts)


def format_time_remaining(delta: timedelta) -> str:
    """
    Format time delta as human-readable string.

    Args:
        delta: Time delta

    Returns:
        Human-readable time string
    """
    if delta.total_seconds() <= 0:
        return "Overdue"

    days = delta.days
    hours, remainder = divmod(delta.seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    parts = []
    if days > 0:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours > 0:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes > 0 and not days:  # Only show minutes if less than a day
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")

    if not parts:
        return "Less than a minute"

    return ", ".join(parts)


def extract_dates_from_text(text: str) -> list:
    """
    Extract potential dates from text.

    Args:
        text: Text to search for dates

    Returns:
        List of potential date strings found
    """
    if not text:
        return []

    # Common date patterns
    patterns = [
        r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b',  # MM/DD/YYYY or DD/MM/YYYY
        r'\b\d{2,4}[/-]\d{1,2}[/-]\d{1,2}\b',  # YYYY/MM/DD
        r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+\d{1,2},?\s+\d{2,4}\b',  # Month DD, YYYY
        r'\b\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+\d{2,4}\b',  # DD Month YYYY
    ]

    dates = []
    text_lower = text.lower()

    for pattern in patterns:
        matches = re.findall(pattern, text_lower, re.IGNORECASE)
        dates.extend(matches)

    return list(set(dates))  # Remove duplicates


def normalize_date_string(date_str: str) -> Optional[str]:
    """
    Normalize various date formats to a standard format.

    Args:
        date_str: Date string to normalize

    Returns:
        Normalized date string or None if parsing fails
    """
    try:
        parsed = date_parser.parse(date_str, fuzzy=True)
        return parsed.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return None
