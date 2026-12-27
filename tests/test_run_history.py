from fastapi.testclient import TestClient
from contracts import execution as ex
from webapp import main, status


def test_history_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "DEFAULT_OUTPUTS", tmp_path)
    monkeypatch.setattr(main, "CURRENT_GENE", None)
    monkeypatch.setattr(main, "JOB", main.JOB.copy())
    monkeypatch.setattr(ex, "invoke", lambda *args: 2)
    legacy = tmp_path / "TEST" / "variant_fetcher"
    legacy.mkdir(parents=True)
    (legacy / "variant_input.json").write_text('{"gene_symbol":"TEST"}')
    previous = ex.create(tmp_path, "TEST")
    with TestClient(main.app) as client:
        assert ex.read(previous / "run.json")["status"] == "interrupted"
        ids = [
            client.post("/api/run", json={"gene": "TEST"}).json()["execution_id"]
            for _ in range(2)
        ]
        assert ids[0] != ids[1]
        histories = client.get("/api/runs?gene=TEST").json()
        assert [r["status"] for r in histories] == [
            "failed",
            "failed",
            "interrupted",
            "legacy",
        ]
        assert client.get("/api/results?gene=TEST").json()["variant_input"] is None
        assert (
            client.get("/api/results?gene=TEST&execution_id=legacy").json()[
                "variant_input"
            ]["gene_symbol"]
            == "TEST"
        )
        q = {"gene": "TEST", "execution_id": ids[1]}
        assert client.get("/api/logs/variant_fetcher", params=q).json()["lines"]
        assert (
            client.get("/api/config", params=q).json()["variant_fetcher"]["gene"]
            == "TEST"
        )
        assert client.post("/api/clear").status_code == 422
        assert (
            client.post("/api/clear", params=dict(scope="run", **q)).json()["removed"]
            == 1
        )
        assert (
            client.get("/api/status?gene=TEST").json()["execution"]["execution_id"]
            == ids[0]
        )
        assert client.get("/api/status", params=q).status_code == 404
        assert previous.exists() and legacy.exists()


def test_partial_json(tmp_path):
    folder = tmp_path / "TEST" / "structure_modeling"
    folder.mkdir(parents=True)
    (folder / "scores.json").write_text("{")
    (folder / "manifest.json").write_text("{}")
    result = status.read_results("TEST", tmp_path)
    assert result["scores"] is None and result["structure_manifest"] == {}
    assert "scores.json" in result["structure_error"]["error_message"]
