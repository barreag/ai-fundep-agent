"""Date utilities for parsing and validating public call deadlines."""

import re
from datetime import datetime
from typing import Optional


# Portuguese month names
MONTH_NAMES_PT = {
    "janeiro": 1,
    "fevereiro": 2,
    "março": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}


def parse_deadline(deadline_str: Optional[str]) -> Optional[datetime]:
    """Parse a Brazilian Portuguese deadline string to datetime.
    
    Supports formats:
    - DD/MM/YYYY (e.g., "28/01/2026")
    - DD.MM.YYYY (e.g., "28.01.2026")
    - DD de MONTH de YYYY (e.g., "28 de janeiro de 2026")
    - MONTH de YYYY (e.g., "janeiro de 2026" - assumes last day of month)
    - DD/MM (assumes current year)
    
    Args:
        deadline_str: Deadline string from public call
        
    Returns:
        Parsed datetime or None if unparseable
    """
    if not deadline_str or not isinstance(deadline_str, str):
        return None
    
    deadline_str = deadline_str.strip().lower()
    
    # Pattern 1: DD/MM/YYYY
    match = re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", deadline_str)
    if match:
        try:
            day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
            return datetime(year, month, day)
        except ValueError:
            pass
    
    # Pattern 2: DD de MONTH de YYYY
    for month_name, month_num in MONTH_NAMES_PT.items():
        pattern = rf"(\d{{1,2}})\s+de\s+{month_name}\s+de\s+(\d{{4}})"
        match = re.search(pattern, deadline_str)
        if match:
            try:
                day, year = int(match.group(1)), int(match.group(2))
                return datetime(year, month_num, day)
            except ValueError:
                pass
    
    # Pattern 3: MONTH de YYYY (assume last day of month)
    for month_name, month_num in MONTH_NAMES_PT.items():
        pattern = rf"{month_name}\s+de\s+(\d{{4}})"
        match = re.search(pattern, deadline_str)
        if match:
            try:
                year = int(match.group(1))
                # Get last day of month
                if month_num == 12:
                    next_month = datetime(year + 1, 1, 1)
                else:
                    next_month = datetime(year, month_num + 1, 1)
                from datetime import timedelta
                last_day = (next_month - timedelta(days=1)).day
                return datetime(year, month_num, last_day)
            except ValueError:
                pass
    
    # Pattern 4: DD/MM (assume current year)
    match = re.search(r"(\d{1,2})[/\-.](\d{1,2})$", deadline_str)
    if match:
        try:
            day, month = int(match.group(1)), int(match.group(2))
            current_year = datetime.now().year
            return datetime(current_year, month, day)
        except ValueError:
            pass
    
    return None


def is_expired(deadline_str: Optional[str]) -> bool:
    """Check if a deadline has passed.
    
    Args:
        deadline_str: Deadline string from public call
        
    Returns:
        True if deadline is in the past, False if future or unparseable
    """
    deadline_dt = parse_deadline(deadline_str)
    if deadline_dt is None:
        return False  # Can't parse = assume not expired (to be safe)
    
    # Compare date-only (ignore time)
    today = datetime.now().date()
    deadline_date = deadline_dt.date()
    
    return deadline_date < today


def format_deadline_status(deadline_str: Optional[str]) -> str:
    """Format deadline with status indicator.
    
    Args:
        deadline_str: Deadline string from public call
        
    Returns:
        Formatted string with emoji status indicator
    """
    if not deadline_str:
        return "N/A"
    
    deadline_dt = parse_deadline(deadline_str)
    if deadline_dt is None:
        return deadline_str  # Return as-is if unparseable
    
    today = datetime.now().date()
    deadline_date = deadline_dt.date()
    days_diff = (deadline_date - today).days
    
    if days_diff < 0:
        return f"❌ {deadline_str} (expirado há {abs(days_diff)} dias)"
    elif days_diff == 0:
        return f"⚠️ {deadline_str} (HOJE)"
    elif days_diff <= 7:
        return f"🟡 {deadline_str} (faltam {days_diff} dias)"
    else:
        return f"🟢 {deadline_str} (faltam {days_diff} dias)"


def get_current_month_year_pt() -> tuple[str, int]:
    """Get current month name in Portuguese and year.
    
    Returns:
        Tuple of (month_name, year)
    """
    now = datetime.now()
    month_num = now.month
    
    # Reverse lookup
    for month_name, num in MONTH_NAMES_PT.items():
        if num == month_num:
            return (month_name, now.year)
    
    return ("janeiro", now.year)  # Fallback


def get_previous_month_year_pt() -> tuple[str, int]:
    """Get previous month name in Portuguese and year.
    
    Returns:
        Tuple of (month_name, year)
    """
    now = datetime.now()
    
    if now.month == 1:
        prev_month_num = 12
        prev_year = now.year - 1
    else:
        prev_month_num = now.month - 1
        prev_year = now.year
    
    # Reverse lookup
    for month_name, num in MONTH_NAMES_PT.items():
        if num == prev_month_num:
            return (month_name, prev_year)
    
    return ("dezembro", prev_year - 1)  # Fallback
