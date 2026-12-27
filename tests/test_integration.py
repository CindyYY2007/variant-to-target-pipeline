"""Offline CLI fixtures for the two external stages. Later stages use installed CLIs."""

import os
import sys

import pytest
from contracts import execution as ex
from webapp.status import read_results

FIXTURE = """
from pathlib import Path
import sys
from contracts.runtime import write_json_atomic as write
from structure_modeling.manifest import build_manifest
d=Path(sys.argv[sys.argv.index("--output-dir")+1])
if d.name=="variant_fetcher":
    write(d/"variant_input.json",dict(gene_symbol="TEST",uniprot_accession="TEST",sequence="A",sequence_length=1,organism=dict(taxid=9606,name="test"),filters=dict(clinical_significance=["test"],reviewed=True),source=dict(retrieved_at="2026-01-01T00:00:00Z"),variants=[]))
else:
    seed=d.parent/"variant_fetcher/variant_input.json"
    (d/"test.pdb").write_text("END\\n")
    write(d/"scores.json",dict(structure_id="test",structure_source="pdb",engine="fixture",engine_version="test",variant_scores=[]))
    write(d/"manifest.json",build_manifest(input_path=seed,parameters=dict(structure_source="pdb",scoring_engine="foldx"),metrics=dict(n_variants_total=0,n_variants_scored=0),outputs=dict(structure="test.pdb",scores="scores.json")))
"""


@pytest.mark.parametrize("snake", [False, True])
def test_offline(tmp_path, monkeypatch, snake):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    for cli in ["run-variant-fetcher", "run-structure-modeling"]:
        path = tmp_path / cli
        path.write_text("#!" + sys.executable + "\n" + FIXTURE)
        path.chmod(0o755)
    base = ex.create(tmp_path, "TEST")
    ok = ex.coordinate(base, snake)
    state = ex.read(base / "run.json")
    assert ok, state["error"]
    assert state["status"] == "done"
    assert read_results("TEST", base=base, state=state)["report"]["gene"] == "TEST"
    assert all((base / r["log"]).exists() for r in state["stages"].values())
    (base / "variant_fetcher/variant_input.json").write_text("{}")
    with pytest.raises(ValueError, match="校验"):
        ex.verify(base, "structure_modeling", ex.read(base / state["config"]))
    if not snake:
        (tmp_path / "run-structure-modeling").write_text("#!/bin/sh\nexit 2\n")
        second = ex.create(tmp_path, "TEST")
        assert not ex.coordinate(second)
        failed = ex.read(second / "run.json")
        assert failed["stages"]["target_validation"]["status"] == "skipped"
        assert read_results("TEST", base=second, state=failed)["report"] is None
