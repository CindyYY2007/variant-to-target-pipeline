"""structure_modeling 模块测试：mapper / scorer / pipeline 及契约校验。"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from Bio.PDB import PDBIO
from Bio.PDB.Atom import Atom
from Bio.PDB.Chain import Chain
from Bio.PDB.Model import Model
from Bio.PDB.Residue import Residue
from Bio.PDB.Structure import Structure as BioStructure

from structure_modeling import mapper, pipeline, scorer
from structure_modeling.mapper import MappedVariant
from structure_modeling.scorer import ScoredVariant
from structure_modeling.structure_source import Structure

_SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"
_THREE = {"A": "ALA", "C": "CYS", "D": "ASP", "E": "GLU", "F": "PHE", "G": "GLY"}


def make_pdb(path: Path, seq: str, bfactors: list[float]) -> Path:
    """用 BioPython 构造一个单链 PDB（resi 从 1 起，与 UniProt 位置一一对应）。"""
    structure = BioStructure("s")
    model = Model(0)
    chain = Chain("A")
    for i, (aa, bf) in enumerate(zip(seq, bfactors), start=1):
        res = Residue((" ", i, " "), _THREE[aa], " ")
        atom = Atom("CA", np.array([float(i), 0.0, 0.0], dtype="float32"), bf, 1.0, " ", " CA ", i, "C")
        res.add(atom)
        chain.add(res)
    model.add(chain)
    structure.add(model)
    io = PDBIO()
    io.set_structure(structure)
    io.save(str(path))
    return path


def _mapped(position, wt, mt, covered=True, match=True, plddt=80.0, chain="A", resnum=None):
    return MappedVariant(
        position=position,
        wildtype=wt,
        mutant=mt,
        feature_id=None,
        hgvs_protein=None,
        covered=covered,
        wildtype_match=match,
        plddt=plddt,
        in_disordered_region=(plddt is not None and plddt < 50),
        chain=chain,
        resnum=resnum if resnum is not None else position,
    )


# --- mapper ---


def test_parse_and_map(tmp_path):
    seq = "ACDEFG"
    pdb = make_pdb(tmp_path / "t.pdb", seq, [90.0, 90.0, 40.0, 90.0, 90.0, 90.0])
    variants = [
        {"position": 3, "wildtype": "D", "mutant": "Y", "feature_id": "VAR_1"},
        {"position": 9, "wildtype": "A", "mutant": "Y"},  # 超出序列长度 -> uncovered
    ]
    out = mapper.map_variants(seq, pdb, variants, plddt_threshold=50)
    assert out[0].covered is True
    assert out[0].wildtype_match is True
    assert out[0].chain == "A"
    assert out[0].resnum == 3
    assert out[0].in_disordered_region is True  # plddt 40 < 50
    assert out[1].covered is False


def test_map_wildtype_mismatch(tmp_path):
    seq = "ACDEFG"
    pdb = make_pdb(tmp_path / "t.pdb", seq, [90.0] * 6)
    variants = [{"position": 3, "wildtype": "K", "mutant": "Y"}]
    out = mapper.map_variants(seq, pdb, variants, plddt_threshold=50)
    assert out[0].covered is True
    assert out[0].wildtype_match is False


def test_map_variants_produces_coordinates(tmp_path):
    seq = "ACDEFG"
    # make_pdb 把残基 i 的 CA 放在 (i, 0, 0)
    pdb = make_pdb(tmp_path / "t.pdb", seq, [90.0] * 6)
    variants = [{"position": 3, "wildtype": "D", "mutant": "Y"}]
    out = mapper.map_variants(seq, pdb, variants, plddt_threshold=50)
    assert out[0].covered is True
    assert out[0].x == 3.0
    assert out[0].y == 0.0
    assert out[0].z == 0.0


# --- scorer ---


def test_mutant_string():
    v = _mapped(600, "V", "E")
    assert scorer.mutant_string(v) == "VA600E"


def test_scorer_location():
    v = _mapped(600, "V", "E")  # 无坐标 → None
    assert scorer.FoldXScorer._location(v) is None
    v.x, v.y, v.z = 1.0, 2.0, 3.0
    assert scorer.FoldXScorer._location(v) == {
        "chain": "A",
        "resnum": 600,
        "x": 1.0,
        "y": 2.0,
        "z": 3.0,
    }


def test_parse_dif(tmp_path):
    dif = tmp_path / "Dif_x.fxout"
    dif.write_text(
        "FoldX 5.1 (2011)\n"
        "------------------------------------------------------\n"
        "PDB file analysed: batch\n"
        "Output type: BuildModel\n"
        "Pdb\ttotal energy\tBackbone Hbond\tSidechain Hbond\n"
        "AF-x_Repair_1.pdb\t2.5\t-0.3\t0.1\n"
        "AF-x_Repair_2.pdb\t-1.0\t0.2\t-0.4\n"
        "AF-x_Repair_1.pdb\t2.5\t-0.3\t0.1\n"  # 重复块
        "AF-x_Repair_2.pdb\t-1.0\t0.2\t-0.4\n",
        encoding="utf-8",
    )
    assert scorer._parse_dif(dif) == {1: 2.5, 2: -1.0}


def test_foldx_scorer_score(tmp_path):
    v_ok = _mapped(600, "V", "E")
    v_uncovered = _mapped(601, "V", "E", covered=False, match=None, plddt=None)

    cmds: list[list[str]] = []

    def fake_runner(cmd, cwd=None):
        cmds.append(cmd)
        if "--command=BuildModel" in cmd:
            (Path(cwd) / "Dif_test.fxout").write_text(
                "FoldX 5.1 (2011)\n"
                "------------------------------------------------------\n"
                "PDB file analysed: batch\n"
                "Output type: BuildModel\n"
                "Pdb\ttotal energy\tBackbone Hbond\n"
                "AF-test_Repair_1.pdb\t1.5\t0.0\n",
                encoding="utf-8",
            )
        return subprocess.CompletedProcess(cmd, 0, "", "")

    s = scorer.FoldXScorer(runner=fake_runner)
    structure = tmp_path / "t.pdb"
    structure.write_text("dummy", encoding="utf-8")
    scored = s.score(structure, [v_ok, v_uncovered], tmp_path / "foldx")

    assert len(scored) == 2
    assert scored[0].ddg == 1.5
    assert scored[1].ddg is None
    mutant_file = tmp_path / "foldx" / "individual_list.txt"
    assert "VA600E;" in mutant_file.read_text(encoding="utf-8")


def test_build_scorer_unsupported():
    with pytest.raises(scorer.ScorerError):
        scorer.build_scorer("mcsd")


def test_resolve_foldx_binary_explicit():
    assert scorer.resolve_foldx_binary("/opt/foldx/foldx") == "/opt/foldx/foldx"


def test_resolve_foldx_binary_env(monkeypatch):
    monkeypatch.setenv("FOLDX_BINARY", "/env/foldx")
    assert scorer.resolve_foldx_binary("foldx") == "/env/foldx"


def test_resolve_foldx_binary_local(tmp_path, monkeypatch):
    monkeypatch.delenv("FOLDX_BINARY", raising=False)
    fake = tmp_path / "foldx"
    fake.write_text("", encoding="utf-8")
    monkeypatch.setattr(scorer, "FOLDX_LOCAL_BINARY", fake)
    assert scorer.resolve_foldx_binary("foldx") == str(fake)


def test_resolve_foldx_binary_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("FOLDX_BINARY", raising=False)
    monkeypatch.setattr(scorer, "FOLDX_LOCAL_BINARY", tmp_path / "nonexistent")
    assert scorer.resolve_foldx_binary("foldx") == "foldx"


def test_foldx_missing_binary_clear_error():
    def raising_runner(cmd, cwd=None):
        raise FileNotFoundError("foldx")

    s = scorer.FoldXScorer(binary="foldx", runner=raising_runner)
    with pytest.raises(scorer.ScorerError, match="未找到 FoldX"):
        s._run(["foldx", "--command=RepairPDB"])


# --- pipeline 端到端 + 契约校验 ---


def _write_variant_input(path: Path, seq: str) -> None:
    path.write_text(
        json.dumps(
            {
                "gene_symbol": "G",
                "uniprot_accession": "P12345",
                "sequence": seq,
                "sequence_length": len(seq),
                "organism": {"taxid": 9606, "name": "Homo sapiens"},
                "filters": {"clinical_significance": ["Pathogenic"], "reviewed": True},
                "source": {"retrieved_at": "2026-01-01T00:00:00+00:00"},
                "variants": [
                    {"position": 3, "wildtype": "D", "mutant": "Y", "clinical_significance": "Pathogenic"}
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


class _FakeScorer:
    engine = "foldx"
    engine_version = "test"

    def score(self, structure_path, variants, work_dir):
        out = []
        for v in variants:
            out.append(
                ScoredVariant(
                    position=v.position,
                    wildtype=v.wildtype,
                    mutant=v.mutant,
                    feature_id=v.feature_id,
                    hgvs_protein=v.hgvs_protein,
                    ddg=1.0 if v.covered else None,
                    ddg_unit="kcal/mol",
                    confidence={
                        "plddt": v.plddt,
                        "covered": v.covered,
                        "wildtype_match": v.wildtype_match,
                        "in_disordered_region": v.in_disordered_region,
                    },
                )
            )
        return out


def _validate_against_schema(instance, schema_name):
    import referencing
    from jsonschema import Draft7Validator
    from referencing.jsonschema import DRAFT7

    registry = referencing.Registry()
    for p in _SCHEMA_DIR.glob("*.json"):
        data = json.loads(p.read_text(encoding="utf-8"))
        registry = registry.with_resource(p.name, DRAFT7.create_resource(data))
    schema = json.loads((_SCHEMA_DIR / schema_name).read_text(encoding="utf-8"))
    Draft7Validator(schema, registry=registry).validate(instance)


def test_pipeline_end_to_end(tmp_path, monkeypatch):
    seq = "ACDEFG"
    variant_input = tmp_path / "variant_input.json"
    _write_variant_input(variant_input, seq)
    pdb = make_pdb(tmp_path / "AF-test.pdb", seq, [90.0] * 6)

    monkeypatch.setattr(
        pipeline,
        "resolve_structure",
        lambda a, o, s: Structure(path=pdb, source="alphafold_db", structure_id=a, version="v4"),
    )
    monkeypatch.setattr(pipeline, "build_scorer", lambda *a, **k: _FakeScorer())

    manifest_path = pipeline.run(input_path=variant_input, output_dir=tmp_path / "out")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scores = json.loads((tmp_path / "out" / "scores.json").read_text(encoding="utf-8"))

    assert manifest["module_name"] == "structure_modeling"
    assert manifest["metrics"]["n_variants_total"] == 1
    assert manifest["metrics"]["n_variants_scored"] == 1
    assert scores["variant_scores"][0]["ddg"] == 1.0

    # 契约校验（manifest 有 $ref，scores 自包含）
    _validate_against_schema(manifest, "structure_modeling_output.schema.json")
    _validate_against_schema(scores, "structure_effect_scores.schema.json")


def test_input_hash_independent_of_run_id(tmp_path, monkeypatch):
    seq = "ACDEFG"
    variant_input = tmp_path / "variant_input.json"
    _write_variant_input(variant_input, seq)
    pdb = make_pdb(tmp_path / "AF-test.pdb", seq, [90.0] * 6)
    monkeypatch.setattr(
        pipeline,
        "resolve_structure",
        lambda a, o, s: Structure(path=pdb, source="alphafold_db", structure_id=a, version="v4"),
    )
    monkeypatch.setattr(pipeline, "build_scorer", lambda *a, **k: _FakeScorer())

    m1 = json.loads(pipeline.run(input_path=variant_input, output_dir=tmp_path / "o1").read_text(encoding="utf-8"))
    m2 = json.loads(pipeline.run(input_path=variant_input, output_dir=tmp_path / "o2").read_text(encoding="utf-8"))
    assert m1["input_hash"] == m2["input_hash"]
    assert m1["run_id"] != m2["run_id"]
