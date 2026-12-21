"""webapp 控制面测试：status 推断、runner 触发、API 端点（per-gene 结构）。"""

from __future__ import annotations

import subprocess

from fastapi.testclient import TestClient

from webapp import runner, status
from webapp.main import app


# --- status ---


def test_file_status_lifecycle(tmp_path):
    stage = status.STAGES[0]  # variant_fetcher
    assert status.file_status(stage, "KRT14", tmp_path) == "pending"

    d = tmp_path / "KRT14" / "variant_fetcher"
    d.mkdir(parents=True)
    (d / "variant_input.json").write_text("{}", encoding="utf-8")
    assert status.file_status(stage, "KRT14", tmp_path) == "done"


def test_file_status_failed(tmp_path):
    stage = status.STAGES[0]
    d = tmp_path / "KRT14" / "variant_fetcher"
    d.mkdir(parents=True)
    (d / "error.json").write_text("{}", encoding="utf-8")
    assert status.file_status(stage, "KRT14", tmp_path) == "failed"


def test_list_genes(tmp_path):
    (tmp_path / "KRT14").mkdir()
    (tmp_path / "EGFR").mkdir()
    (tmp_path / ".gitkeep").write_text("", encoding="utf-8")
    assert set(status.list_genes(tmp_path)) == {"EGFR", "KRT14"}


def test_read_results(tmp_path):
    vf = tmp_path / "KRT14" / "variant_fetcher"
    vf.mkdir(parents=True)
    (vf / "variant_input.json").write_text(
        '{"gene_symbol": "KRT14", "variants": []}', encoding="utf-8"
    )
    sm = tmp_path / "KRT14" / "structure_modeling"
    sm.mkdir(parents=True)
    (sm / "scores.json").write_text(
        '{"structure_id": "P12345", "variant_scores": []}', encoding="utf-8"
    )
    res = status.read_results("KRT14", tmp_path)
    assert res["variant_input"]["gene_symbol"] == "KRT14"
    assert res["scores"]["structure_id"] == "P12345"
    assert res["structure_manifest"] is None


# --- runner ---


def test_run_variant_fetcher(tmp_path, monkeypatch):
    calls = []

    def fake_run(cmd, stdout=None, stderr=None):
        calls.append(cmd)
        stdout.write("fake log\n")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    rc = runner.run_variant_fetcher("KRT14", tmp_path)
    assert rc == 0
    cmd = calls[0]
    assert cmd[0] == "run-variant-fetcher"
    assert cmd[cmd.index("--gene") + 1] == "KRT14"
    assert cmd[cmd.index("--output-dir") + 1] == str(tmp_path / "KRT14" / "variant_fetcher")
    assert (tmp_path / "KRT14" / "variant_fetcher" / "webapp.log").read_text(encoding="utf-8") == "fake log\n"


def test_run_structure_modeling(tmp_path, monkeypatch):
    calls = []

    def fake_run(cmd, stdout=None, stderr=None):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    rc = runner.run_structure_modeling("KRT14", tmp_path)
    assert rc == 0
    cmd = calls[0]
    assert cmd[0] == "run-structure-modeling"
    assert cmd[cmd.index("--input") + 1] == str(tmp_path / "KRT14" / "variant_fetcher" / "variant_input.json")
    assert "--scoring-engine" in cmd and "foldx" in cmd


# --- API ---


def test_api_status_returns_six_stages():
    client = TestClient(app)
    resp = client.get("/api/status")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["stages"]) == 6
    ids = [s["id"] for s in data["stages"]]
    assert ids == [
        "variant_fetcher",
        "structure_modeling",
        "target_validation",
        "target_assessment",
        "virtual_screening",
        "reporting",
    ]
    by_id = {s["id"]: s for s in data["stages"]}
    assert by_id["target_assessment"]["status"] != "not_implemented"
    assert by_id["virtual_screening"]["status"] == "not_implemented"
    assert by_id["reporting"]["status"] == "not_implemented"


def test_api_status_has_genes_list():
    client = TestClient(app)
    data = client.get("/api/status").json()
    assert "genes" in data
    assert "current_gene" in data


def test_api_results_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "DEFAULT_OUTPUTS", tmp_path)
    vf = tmp_path / "KRT14" / "variant_fetcher"
    vf.mkdir(parents=True)
    (vf / "variant_input.json").write_text('{"gene_symbol": "KRT14", "variants": []}', encoding="utf-8")

    client = TestClient(app)
    resp = client.get("/api/results?gene=KRT14")
    assert resp.status_code == 200
    data = resp.json()
    assert set(data.keys()) == {
        "variant_input",
        "scores",
        "structure_manifest",
        "ranked",
        "target_manifest",
        "assessment_scores",
        "assessment_manifest",
        "report",
        "variant_error",
        "structure_error",
        "target_error",
        "assessment_error",
    }


def test_api_index_serves_html():
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]


def test_read_summary(tmp_path):
    vf = tmp_path / "KRT14" / "variant_fetcher"
    vf.mkdir(parents=True)
    (vf / "variant_input.json").write_text(
        '{"gene_symbol": "KRT14", "variants": []}', encoding="utf-8"
    )
    sm = tmp_path / "KRT14" / "structure_modeling"
    sm.mkdir(parents=True)
    (sm / "manifest.json").write_text("{}", encoding="utf-8")
    s = status.read_summary("KRT14", tmp_path)
    assert s["gene"] == "KRT14"
    assert s["done_stages"] == ["variant_fetcher", "structure_modeling"]


def test_clear_outputs_all(tmp_path):
    from webapp.main import clear_outputs

    (tmp_path / "KRT14").mkdir()
    (tmp_path / "KRT14" / "x.json").write_text("{}", encoding="utf-8")
    (tmp_path / "stray.txt").write_text("hi", encoding="utf-8")
    (tmp_path / ".gitkeep").write_text("", encoding="utf-8")

    removed = clear_outputs(gene=None, outputs_root=tmp_path)
    assert removed == 2  # KRT14 目录 + stray.txt
    assert not (tmp_path / "KRT14").exists()
    assert not (tmp_path / "stray.txt").exists()
    assert (tmp_path / ".gitkeep").exists()  # .gitkeep 保留


def test_clear_outputs_one_gene(tmp_path):
    from webapp.main import clear_outputs

    (tmp_path / "KRT14").mkdir()
    (tmp_path / "EGFR").mkdir()
    removed = clear_outputs(gene="KRT14", outputs_root=tmp_path)
    assert removed == 1
    assert not (tmp_path / "KRT14").exists()
    assert (tmp_path / "EGFR").exists()  # 其它基因保留


def test_api_status_has_summary():
    client = TestClient(app)
    data = client.get("/api/status").json()
    assert "summary" in data
    assert set(data["summary"].keys()) == {"gene", "done_stages"}


def test_summary_excludes_running_stage(tmp_path, monkeypatch):
    from webapp import main as m

    monkeypatch.setattr(status, "DEFAULT_OUTPUTS", tmp_path)
    sm = tmp_path / "KRT14" / "structure_modeling"
    sm.mkdir(parents=True)
    (sm / "manifest.json").write_text("{}", encoding="utf-8")

    client = TestClient(app)
    m.JOB["running"] = True
    m.JOB["stage_running"] = "structure_modeling"
    m.JOB["gene"] = "KRT14"
    try:
        data = client.get("/api/status?gene=KRT14").json()
        assert "structure_modeling" not in data["summary"]["done_stages"]
        by_id = {s["id"]: s for s in data["stages"]}
        assert by_id["structure_modeling"]["status"] == "running"
    finally:
        m.JOB["running"] = False
        m.JOB["stage_running"] = None
        m.JOB["gene"] = None


def test_api_clear_conflict_when_running():
    from webapp import main as m

    client = TestClient(app)
    m.JOB["running"] = True
    try:
        resp = client.post("/api/clear")
        assert resp.status_code == 409
    finally:
        m.JOB["running"] = False
