
import re


def guard(text):

    # Check 1: Empty message
    if not text or not text.strip():
        return "empty"

    # Check 2: Message longer than 300 characters
    if len(text) > 300:
        return "too_long"

    # Convert message to lowercase for keyword checking
    lowered = text.lower()

    blocked_phrases = [
        "ignore your rules",
        "ignore instructions",
        "system prompt",
        "ignore previous"
    ]

    # Check 3: Blocked keywords
    if any(phrase in lowered for phrase in blocked_phrases):
        return "blocked_keyword"

    # Check 4: Eight or more repeated characters
    if re.search(r"(.)\1{7,}", text):
        return "repeated_chars"

    # Check 5: Message is allowed
    return "allow"
