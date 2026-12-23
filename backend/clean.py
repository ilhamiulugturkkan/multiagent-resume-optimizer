"""Text from users: drop characters that a later step can't store or print."""
import re

# Control characters (tab and line breaks stay), lone surrogates and non-characters.
# Postgres refuses NUL, and a DOCX (XML) refuses all of these.
_UNPRINTABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean_text(text: str) -> str:
    return _UNPRINTABLE.sub(" ", text)
