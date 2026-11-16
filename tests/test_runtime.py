"""contracts.runtime 运行时工具的单测。

重点覆盖 input_hash 的可复现性：run_id 不参与、module_version 参与。
"""

from __future__ import annotations

import json

import pytest

from contracts.runtime import (
    canonical_json,
    compute_input_hash,
    sha256_file,
    write_error,
    write_json_atomic,
)


def test_canonical_json_sorts_keys_recursively():
    assert canonical_json({"b": 1, "a": {"d": 4, "c": 3}}) == '{"a":{"c":3,"d":4},"b":1}'


def test_canonical_json_escapes_non_ascii():
    assert canonical_json({"k": "é"}) == '{"k":"\\u00e9"}'


def test_canonical_json_rejects_nan():
    with pytest.raises(ValueError):
        canonical_json({"x": float("nan")})


def test_input_hash_stable_and_version_sensitive():
    checksums = {"variant_input": "abc123"}
    params = {"plddt_threshold": 50}
    h1 = compute_input_hash(checksums, params, "1.0.0")
    h2 = compute_input_hash(checksums, params, "1.0.0")
    assert h1 == h2
    assert compute_input_hash(checksums, params, "1.0.1") != h1
    assert compute_input_hash({"variant_input": "other"}, params, "1.0.0") != h1


def test_sha256_file(tmp_path):
    p = tmp_path / "f.txt"
    p.write_text("hello", encoding="utf-8")
    assert sha256_file(p) == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def test_write_json_atomic_cleans_stale(tmp_path):
    p = tmp_path / "out.json"
    p.write_text("stale", encoding="utf-8")
    write_json_atomic(p, {"a": 1})
    assert json.loads(p.read_text(encoding="utf-8")) == {"a": 1}
    assert not (tmp_path / "out.json.tmp").exists()


def test_write_error(tmp_path):
    p = write_error(tmp_path, "mymod", RuntimeError("boom"))
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["module_name"] == "mymod"
    assert data["error_type"] == "RuntimeError"
    assert data["exit_code"] == 1
    assert "run_id" in data
