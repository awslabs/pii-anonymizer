# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Shared matching utilities for PII replacement across all text-based formats."""

import re
import logging

logger = logging.getLogger(__name__)

# Characters treated as equivalent when matching a detected value against
# document text. Detectors typically emit ASCII punctuation, while source
# documents (Word, PDF extraction, OCR) often carry the typographic forms,
# e.g. detected "O'Brien" vs document "O’Brien" (U+2019).
_APOSTROPHE_CHARS = "'\u2018\u2019\u02bb\u02bc`\u00b4"
_DOUBLE_QUOTE_CHARS = '"\u201c\u201d\u201e\u00ab\u00bb'
_DASH_CHARS = "-\u00ad\u2010\u2011\u2012\u2013\u2014\u2212"


def _char_class(chars):
    return "[" + "".join(re.escape(c) for c in chars) + "]"


_APOSTROPHE_RE = _char_class(_APOSTROPHE_CHARS)
_DOUBLE_QUOTE_RE = _char_class(_DOUBLE_QUOTE_CHARS)
_DASH_RE = _char_class(_DASH_CHARS)

# A detected value that is exactly nine digits, grouped 3-2-4 with hyphen or
# space separators or contiguous, is matched in any of those formats:
# "123-45-6789", "123 45 6789", and "123456789" are the same SSN.
_SSN_RE = re.compile(r"(\d{3})[-\s]?(\d{2})[-\s]?(\d{4})")


def normalize_text(text):
    """Normalize text for comparison: canonicalize colons, collapse whitespace, strip."""
    text = re.sub(r"\s*:\s*", ": ", text)
    return re.sub(r"\s+", " ", text).strip()


def _build_variant_pattern(orig):
    """Compile a variant-aware pattern for one detected PII value.

    Matching is case-insensitive, treats smart-quote/apostrophe (and double
    quote / dash) forms as equivalent, lets whitespace runs and colon
    spacing vary, and matches SSN-shaped values across separator formats.

    When the value starts or ends with a word character, that side must not
    be adjacent to another word character, so "Smith" does not corrupt
    "Smithson" and an SSN does not match inside a longer digit string.
    """
    stripped = orig.strip()
    if not stripped:
        return None

    ssn = _SSN_RE.fullmatch(stripped)
    if ssn:
        body = r"{}[-\s]?{}[-\s]?{}".format(*ssn.groups())
    else:
        parts = []
        i = 0
        while i < len(stripped):
            ch = stripped[i]
            if ch.isspace():
                j = i
                while j < len(stripped) and stripped[j].isspace():
                    j += 1
                # Whitespace beside a colon is absorbed by the colon token
                # below, so "Name: John", "Name:John", and "Name : John"
                # all match each other.
                if j < len(stripped) and stripped[j] == ":":
                    i = j
                    continue
                parts.append(r"\s+")
                i = j
                continue
            if ch == ":":
                parts.append(r"\s*:\s*")
                i += 1
                while i < len(stripped) and stripped[i].isspace():
                    i += 1
                continue
            if ch in _APOSTROPHE_CHARS:
                parts.append(_APOSTROPHE_RE)
            elif ch in _DOUBLE_QUOTE_CHARS:
                parts.append(_DOUBLE_QUOTE_RE)
            elif ch in _DASH_CHARS:
                parts.append(_DASH_RE)
            else:
                parts.append(re.escape(ch))
            i += 1
        body = "".join(parts)

    prefix = r"(?<!\w)" if stripped[0].isalnum() or stripped[0] == "_" else ""
    suffix = r"(?!\w)" if stripped[-1].isalnum() or stripped[-1] == "_" else ""
    return re.compile(prefix + body + suffix, re.IGNORECASE)


def replace_pii_in_text(text, pii_mapping):
    """Replace PII in text, including case/punctuation/format variants.

    Replaces longest matches first. Uses placeholders to prevent synthetic
    values from being corrupted by later replacements. Every occurrence of
    a detected value is replaced, whether it appears exactly as detected
    or as a variant (different case, smart quotes, SSN separator format,
    whitespace/colon spacing); see _build_variant_pattern.

    Args:
        text: The text to perform replacements in
        pii_mapping: dict {original: synthetic}

    Returns:
        tuple: (replaced_text, found_originals set, replacement_count,
        match_types dict, occurrence_counts dict)
        replacement_count is the number of mapping entries matched (as
        before); occurrence_counts[original] is the number of occurrences
        replaced, variants included. match_types[original] is "exact" if
        at least one occurrence matched literally, else "normalized".
    """
    found_originals = set()
    match_types = {}
    occurrence_counts = {}
    count = 0
    placeholders = {}

    if not text or not pii_mapping:
        return text, found_originals, count, match_types, occurrence_counts

    sorted_mapping = sorted(pii_mapping.items(), key=lambda x: len(x[0]), reverse=True)

    def _make_ph():
        """Generate placeholder using Unicode PUA chars — unmatchable by any PII, XML-safe."""
        nonlocal count
        n = count
        count += 1
        return "\ue000" + "\ue001" * (n + 1) + "\ue000"

    for orig, syn in sorted_mapping:
        if not orig or not orig.strip():
            continue
        pattern = _build_variant_pattern(orig)
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        ph = _make_ph()
        placeholders[ph] = syn
        text, replaced = pattern.subn(ph, text)
        occurrence_counts[orig] = replaced
        match_types[orig] = (
            "exact" if any(m.group() == orig for m in matches) else "normalized"
        )
        found_originals.add(orig)

    # Final: swap placeholders with actual synthetic values
    for ph, syn in placeholders.items():
        text = text.replace(ph, syn)

    return text, found_originals, count, match_types, occurrence_counts
