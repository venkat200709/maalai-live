import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_site_is_kept_without_readings() -> None:
    listing = subprocess.run(
        ["git", "ls-files", "site"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    kept = listing.stdout.splitlines()
    assert "site/index.html" in kept
    assert not [name for name in kept if "/live/" in name or "/own/" in name]
