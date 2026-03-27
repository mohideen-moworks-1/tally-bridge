"""
Duplicate detection for Tally-to-Zoho conversion.

Identifies exact-match duplicate rows by key columns and detects
near-duplicate ledger/contact names using edit distance and common
abbreviation patterns.
"""

import re
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd

# Default key columns for duplicate detection
DEFAULT_KEY_COLUMNS = ["voucher_number", "date", "amount"]

# Common abbreviation pairs for name similarity detection
_ABBREVIATION_PAIRS = [
    ("ltd", "limited"),
    ("pvt", "private"),
    ("pvt.", "private"),
    ("inc", "incorporated"),
    ("inc.", "incorporated"),
    ("corp", "corporation"),
    ("corp.", "corporation"),
    ("co", "company"),
    ("co.", "company"),
    ("llp", "limited liability partnership"),
    ("llc", "limited liability company"),
    ("&", "and"),
    ("bros", "brothers"),
    ("bros.", "brothers"),
    ("intl", "international"),
    ("intl.", "international"),
    ("mfg", "manufacturing"),
    ("mfg.", "manufacturing"),
    ("engg", "engineering"),
    ("engg.", "engineering"),
    ("tech", "technologies"),
    ("assoc", "associates"),
    ("assoc.", "associates"),
    ("govt", "government"),
    ("govt.", "government"),
    ("svcs", "services"),
    ("ind", "industries"),
    ("ind.", "industries"),
    ("infra", "infrastructure"),
    ("a/c", "account"),
    ("acct", "account"),
]


def _normalize_for_key(value) -> str:
    """Convert a value to a normalized string key for comparison."""
    if value is None:
        return ""
    if isinstance(value, float) and value != value:  # NaN
        return ""
    return str(value).strip()


def detect_duplicates(
    df: pd.DataFrame,
    key_columns: Optional[List[str]] = None,
) -> Tuple[pd.DataFrame, List[str]]:
    """
    Identify duplicate rows in a DataFrame by key columns.

    The original DataFrame is returned unchanged. Warnings are generated
    for each pair of rows that share the same key column values.

    Default key columns: voucher_number + date + amount. If any of the
    default columns are missing from the DataFrame, they are skipped
    (only columns present in the DataFrame are used).

    Args:
        df: The pandas DataFrame to check for duplicates.
        key_columns: List of column names to use as the composite key.
                     Defaults to DEFAULT_KEY_COLUMNS.

    Returns:
        (original_df, warnings) where original_df is the input DataFrame
        unchanged, and warnings is a list of human-readable warning strings.
    """
    if df is None or df.empty:
        return df, []

    if key_columns is None:
        key_columns = DEFAULT_KEY_COLUMNS

    # Filter to columns that actually exist in the DataFrame
    available_columns = [col for col in key_columns if col in df.columns]
    if not available_columns:
        return df, ["No key columns found in DataFrame for duplicate detection"]

    warnings: List[str] = []

    # Build a composite key for each row and group by that key
    key_groups: Dict[tuple, List[int]] = {}
    for idx, row in df.iterrows():
        key = tuple(_normalize_for_key(row.get(col)) for col in available_columns)
        # Skip rows where all key values are empty
        if all(k == "" for k in key):
            continue
        if key not in key_groups:
            key_groups[key] = []
        key_groups[key].append(idx)

    # Generate warnings for groups with more than one row
    for key, row_indices in key_groups.items():
        if len(row_indices) < 2:
            continue

        # Build a descriptive key string
        key_parts = []
        for col, val in zip(available_columns, key):
            # Use friendly column names
            display_name = col.replace("_", " ").title()
            key_parts.append(f"{display_name} '{val}'")
        key_description = ", ".join(key_parts)

        # Warn about each pair
        for i in range(len(row_indices)):
            for j in range(i + 1, len(row_indices)):
                row_a = row_indices[i]
                row_b = row_indices[j]
                # Use 1-based row numbers for user-friendliness (add 2 for header + 0-index)
                warnings.append(
                    f"Possible duplicate: Row {row_a + 2} and Row {row_b + 2} "
                    f"have same {key_description}"
                )

    return df, warnings


def _edit_distance(s1: str, s2: str) -> int:
    """
    Compute the Levenshtein edit distance between two strings.

    Uses the standard dynamic programming approach with O(min(m,n)) space.
    """
    if len(s1) < len(s2):
        return _edit_distance(s2, s1)

    if len(s2) == 0:
        return len(s1)

    previous_row = list(range(len(s2) + 1))

    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            # Insertions, deletions, substitutions
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (0 if c1 == c2 else 1)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row

    return previous_row[-1]


def _normalize_name_for_comparison(name: str) -> str:
    """
    Normalize a name for similarity comparison.

    Lowercases, strips punctuation (except &), collapses whitespace,
    and expands common abbreviations.
    """
    text = name.lower().strip()

    # Remove common suffixes that don't affect identity
    text = re.sub(r"\.$", "", text)

    # Expand abbreviations
    words = text.split()
    expanded = []
    for word in words:
        word_clean = word.rstrip(".,;:")
        replaced = False
        for abbr, full in _ABBREVIATION_PAIRS:
            if word_clean == abbr:
                expanded.append(full)
                replaced = True
                break
        if not replaced:
            expanded.append(word_clean)

    text = " ".join(expanded)

    # Remove extra punctuation (keep alphanumeric and spaces)
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


def detect_similar_names(
    names: List[str],
    threshold: float = 0.15,
) -> List[Tuple[str, str]]:
    """
    Find near-duplicate ledger or contact names in a list.

    Uses a combination of:
    1. Abbreviation expansion (e.g. "Ltd" -> "Limited", "Pvt" -> "Private")
    2. Levenshtein edit distance on normalized forms

    Two names are considered similar if, after normalization, their edit distance
    relative to the longer name's length is below the threshold.

    Args:
        names: List of name strings to compare.
        threshold: Maximum ratio of edit_distance / max_length to consider
                   names as similar. Default 0.15 (15% difference allowed).

    Returns:
        List of (name_a, name_b) tuples where name_a and name_b are the
        original (un-normalized) names that appear to be near-duplicates.
    """
    if not names or len(names) < 2:
        return []

    # Deduplicate input while preserving original forms
    unique_names = list(dict.fromkeys(names))
    if len(unique_names) < 2:
        return []

    # Pre-compute normalized forms
    normalized: List[Tuple[str, str]] = [
        (name, _normalize_name_for_comparison(name)) for name in unique_names
    ]

    similar_pairs: List[Tuple[str, str]] = []
    seen_pairs: Set[Tuple[str, str]] = set()

    for i in range(len(normalized)):
        orig_a, norm_a = normalized[i]
        if not norm_a:
            continue

        for j in range(i + 1, len(normalized)):
            orig_b, norm_b = normalized[j]
            if not norm_b:
                continue

            # Skip if the normalized forms are identical (exact match after normalization)
            # These are definitely duplicates
            if norm_a == norm_b:
                pair_key = (min(orig_a, orig_b), max(orig_a, orig_b))
                if pair_key not in seen_pairs:
                    seen_pairs.add(pair_key)
                    similar_pairs.append((orig_a, orig_b))
                continue

            # Quick length check -- if lengths differ by more than 50%, skip
            max_len = max(len(norm_a), len(norm_b))
            min_len = min(len(norm_a), len(norm_b))
            if min_len < max_len * 0.5:
                continue

            # Compute edit distance
            dist = _edit_distance(norm_a, norm_b)
            ratio = dist / max_len if max_len > 0 else 0

            if ratio <= threshold:
                pair_key = (min(orig_a, orig_b), max(orig_a, orig_b))
                if pair_key not in seen_pairs:
                    seen_pairs.add(pair_key)
                    similar_pairs.append((orig_a, orig_b))

    return similar_pairs
