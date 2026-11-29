"""Pure formatting helpers for the converter UI (no tkinter dependency)."""
from __future__ import annotations

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def format_size(num_bytes: float) -> str:
    """Format a byte count using binary units, e.g. 51862140928 -> '48.3 GB'."""
    size = float(num_bytes)
    for unit in _UNITS[:-1]:
        if abs(size) < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} {_UNITS[-1]}"


def format_free_space(bytes_free: float) -> str:
    """Format free disk space, e.g. '48.3 GB free'."""
    return f"{format_size(bytes_free)} free"


def format_eta(seconds: float) -> str:
    """Format seconds as m:ss or h:mm:ss."""
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_progress(d: dict) -> tuple[float | None, str]:
    """Turn a yt-dlp progress dict into (percent or None, status text).

    percent is None when no total size is known (indeterminate progress).
    """
    status = d.get("status")
    if status == "finished":
        return None, "Download finished, processing..."
    if status != "downloading":
        return None, ""

    downloaded = d.get("downloaded_bytes") or 0
    total = d.get("total_bytes") or d.get("total_bytes_estimate")
    speed = d.get("speed")
    eta = d.get("eta")

    parts = []
    percent = None
    if total:
        percent = max(0.0, min(100.0, downloaded / total * 100))
        parts.append(f"{percent:.1f}%")
    else:
        parts.append(f"{format_size(downloaded)} downloaded")
    if speed:
        parts.append(f"{speed / (1024 * 1024):.2f} MB/s")
    if eta is not None:
        parts.append(f"ETA {format_eta(eta)}")
    return percent, " - ".join(parts)
