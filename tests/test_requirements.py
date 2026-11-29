import re
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parent.parent / "requirements.txt"


def test_yt_dlp_has_minimum_version():
    lines = [l.strip() for l in REQUIREMENTS.read_text().splitlines()]
    entries = [l for l in lines if re.match(r"yt-dlp\b", l, re.IGNORECASE)]
    assert len(entries) == 1, "requirements.txt must list yt-dlp exactly once"
    match = re.fullmatch(r"yt-dlp\s*>=\s*(\d{4})\.(\d{2})\.(\d{2})", entries[0], re.IGNORECASE)
    assert match, f"yt-dlp must have a lower bound (yt-dlp>=YYYY.MM.DD), got {entries[0]!r}"
    assert tuple(map(int, match.groups())) >= (2023, 12, 30)
