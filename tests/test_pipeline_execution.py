import os
import subprocess
import sys

import pytest
from contracts import execution as ex
from contracts.runtime import write_json_atomic


@pytest.mark.parametrize("mode", ["exit", "timeout", "empty", "invalid", "missing"])
def test_fail_fast(tmp_path, monkeypatch, mode):
    base = ex.create(tmp_path, "TEST")
    calls = []

    def invoke(args, stream, timeout):
        calls.append(args[0])
        if mode == "missing":
            raise FileNotFoundError("missing command")
        if mode == "timeout":
            raise subprocess.TimeoutExpired(args, timeout)
        if mode == "invalid":
            write_json_atomic(base / ex.STAGES[0] / ex.DATA[0], {})
        return 4 if mode == "exit" else 0

    monkeypatch.setattr(ex, "invoke", invoke)
    assert not ex.coordinate(base)
    assert calls == ["run-variant-fetcher"]
    state = ex.read(base / "run.json")
    assert state["status"] == ("timeout" if mode == "timeout" else "failed")
    assert [s["status"] for s in state["stages"].values()] == [
        state["status"],
        "skipped",
        "skipped",
        "skipped",
    ]
    assert (base / ex.STAGES[0] / "webapp.log").stat().st_size
    assert (base / ex.STAGES[0] / "error.json").exists()


def test_timeout_and_lock(tmp_path):
    fd = ex.lock(tmp_path)
    try:
        with pytest.raises(BlockingIOError):
            ex.lock(tmp_path)
        with (tmp_path / "log").open("w") as stream, pytest.raises(
            subprocess.TimeoutExpired
        ):
            ex.invoke(
                [sys.executable, "-c", "import time; time.sleep(30)"], stream, 0.1
            )
    finally:
        os.close(fd)


def test_atomic_failure(tmp_path):
    path = tmp_path / "state.json"
    write_json_atomic(path, {"good": True})
    with pytest.raises(TypeError):
        write_json_atomic(path, {"bad": object()})
    assert ex.read(path) == {"good": True}
    assert list(tmp_path.iterdir()) == [path]
