import subprocess
import sys


def test_preview(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    result = subprocess.run(
        [sys.executable, "-m", "contracts.cli", "dry-run", "--gene", "TEST"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "target_assessment" in result.stdout
    assert "virtual_screening" not in result.stdout and "reporting" not in result.stdout
