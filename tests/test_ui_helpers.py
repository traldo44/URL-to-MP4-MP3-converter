import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ui_helpers import format_eta, format_free_space, format_progress  # noqa: E402

GB = 1024 ** 3
MB = 1024 ** 2


def test_format_free_space_gb():
    assert format_free_space(48.3 * GB) == "48.3 GB free"


def test_format_free_space_small_and_large_units():
    assert format_free_space(512) == "512 B free"
    assert format_free_space(700 * MB) == "700.0 MB free"
    assert format_free_space(2 * 1024 * GB) == "2.0 TB free"


def test_format_eta():
    assert format_eta(37) == "0:37"
    assert format_eta(125) == "2:05"
    assert format_eta(3725) == "1:02:05"


def test_format_progress_with_total():
    d = {"status": "downloading", "downloaded_bytes": 42, "total_bytes": 100,
         "speed": 3.15 * MB, "eta": 37}
    assert format_progress(d) == (42.0, "42.0% - 3.15 MB/s - ETA 0:37")


def test_format_progress_uses_estimate_and_clamps():
    d = {"status": "downloading", "downloaded_bytes": 150, "total_bytes_estimate": 100}
    assert format_progress(d) == (100.0, "100.0%")


def test_format_progress_without_total_is_indeterminate():
    d = {"status": "downloading", "downloaded_bytes": 5 * MB, "total_bytes": None,
         "speed": 1 * MB, "eta": None}
    assert format_progress(d) == (None, "5.0 MB downloaded - 1.00 MB/s")


def test_format_progress_finished_and_other():
    assert format_progress({"status": "finished"}) == (None, "Download finished, processing...")
    assert format_progress({"status": "error"}) == (None, "")
