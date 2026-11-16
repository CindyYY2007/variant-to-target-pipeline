"""variant_fetcher 契约测试。

聚焦 sequence / sequence_length 字段：确保种子输入携带参考氨基酸序列，
且与 schema 校验一致（供下游 structure_modeling 消费）。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from variant_fetcher import fetcher

_SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "variant_input.schema.json"

# 与 UniProtKB search 返回结构一致的样例（精简）
_SEQ_VALUE = "MTTCSRQFTSSSSMKGSCGIGGGIGGGSSRISSVLAGGSCRAPSTYGGG"
_ENTRY = {
    "primaryAccession": "P02533",
    "uniProtkbId": "K1C14_HUMAN",
    "organism": {"taxonId": 9606, "scientificName": "Homo sapiens"},
    "sequence": {
        "value": _SEQ_VALUE,
        "length": len(_SEQ_VALUE),
    },
}


def test_sequence_and_length_are_written(tmp_path, monkeypatch):
    monkeypatch.setattr(fetcher, "resolve_accession", lambda *a, **k: (_ENTRY, "2025_01"))
    monkeypatch.setattr(
        fetcher,
        "fetch_variations",
        lambda accession: {"proteinName": "Keratin", "features": []},
    )
    out_path = fetcher.run(
        gene="KRT14",
        output_dir=tmp_path,
        significance=["Pathogenic"],
        reviewed=True,
        organism_id=9606,
        schema_path=_SCHEMA_PATH,
    )
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["sequence"] == _ENTRY["sequence"]["value"]
    assert data["sequence_length"] == _ENTRY["sequence"]["length"]
    assert len(data["sequence"]) == data["sequence_length"]


def test_missing_sequence_raises_fetcher_error(tmp_path, monkeypatch):
    entry = {**_ENTRY}
    entry.pop("sequence")
    monkeypatch.setattr(fetcher, "resolve_accession", lambda *a, **k: (entry, "2025_01"))
    monkeypatch.setattr(fetcher, "fetch_variations", lambda accession: {"features": []})
    with pytest.raises(fetcher.FetcherError):
        fetcher.run(
            gene="KRT14",
            output_dir=tmp_path,
            significance=["Pathogenic"],
            reviewed=True,
            organism_id=9606,
            schema_path=_SCHEMA_PATH,
        )


def test_output_validates_against_schema(tmp_path, monkeypatch):
    monkeypatch.setattr(fetcher, "resolve_accession", lambda *a, **k: (_ENTRY, "2025_01"))
    monkeypatch.setattr(
        fetcher,
        "fetch_variations",
        lambda accession: {"proteinName": "Keratin", "features": []},
    )
    out_path = fetcher.run(
        gene="KRT14",
        output_dir=tmp_path,
        significance=["Pathogenic"],
        reviewed=True,
        organism_id=9606,
        schema_path=_SCHEMA_PATH,
    )
    data = json.loads(out_path.read_text(encoding="utf-8"))
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    import jsonschema

    jsonschema.validate(instance=data, schema=schema)
