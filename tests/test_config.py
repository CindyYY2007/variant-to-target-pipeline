import pytest
import yaml
from contracts.config import ROOT, load_config, command
from contracts.execution import create, read


def test_snapshot(tmp_path):
    base = create(tmp_path, "TEST")
    cfg = read(base / "config.snapshot.json")
    assert cfg["assessment"] == read(base / "plan.json")
    assert cfg["variant_fetcher"]["gene"] == "TEST"
    assert cfg["assessment"]["score_threshold"] == 0.5


def test_custom_config(tmp_path):
    cfg = load_config()
    plan = cfg.pop("assessment")
    cfg["structure"]["plddt_threshold"] = 69
    path = tmp_path / "default.yaml"
    path.write_text(yaml.safe_dump(cfg))
    (tmp_path / "target_assessment.yaml").write_text(yaml.safe_dump(plan))
    args = command("structure_modeling", tmp_path, load_config(directory=tmp_path))
    assert args[args.index("--plddt-threshold") + 1] == "69"
    cfg["runtime"]["timeouts"]["structure_modeling"] = 0
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(ValueError, match="timeouts"):
        load_config(directory=tmp_path)
