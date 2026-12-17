"""Text and CSV primitives for artifact evaluation."""

import csv
import io
import re
import unicodedata


def normalize_text(text, *, ignore_case=False):
    """Normalize Unicode and collapse layout whitespace."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    return text.casefold() if ignore_case else text


def text_error(actual, expected):
    """Levenshtein distance divided by the longer string length."""
    if len(actual) < len(expected):
        actual, expected = expected, actual
    row = list(range(len(expected) + 1))
    for i, left in enumerate(actual, 1):
        next_row = [i]
        for j, right in enumerate(expected, 1):
            next_row.append(min(row[j] + 1, next_row[-1] + 1,
                                row[j - 1] + (left != right)))
        row = next_row
    return row[-1] / max(len(actual), 1)


def parse_csv(data, *, skip_blank_rows=True):
    """Read a rectangular UTF-8 CSV. Preserve field values such as '05'."""
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    rows = [row for row in reader if row or not skip_blank_rows]
    if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("Expected a nonempty rectangular CSV")
    return rows


def word_count(text):
    """Count whitespace-delimited words."""
    return len(text.split())


def words_containing(text, fragment):
    """Return ASCII words in reading order, once per substring occurrence."""
    if not fragment:
        raise ValueError("Expected a nonempty fragment")
    occurrence = re.compile(re.escape(fragment), re.IGNORECASE | re.ASCII)
    return [word for word in re.findall(r"[A-Za-z]+", text)
            for _ in occurrence.finditer(word)]
