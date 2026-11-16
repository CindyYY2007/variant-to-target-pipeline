"""variant_fetcher 核心逻辑。

从 UniProt/ClinVar 按基因拉取「Pathogenic / Likely pathogenic」且「UniProt 已审编
（有 ftId）」的位点，产出符合 `schemas/variant_input.schema.json` 的种子输入 JSON。

独立性说明：本模块不依赖 `contracts/` 生成的 Pydantic 代码，而是直接用 `jsonschema`
对 SSOT（`schemas/variant_input.schema.json`）做运行时校验，可独立运行。
"""

from __future__ import annotations

import json
import os
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import requests

try:
    import jsonschema
except ImportError:  # pragma: no cover - 可选依赖，缺失时跳过校验
    jsonschema = None

MODULE_NAME = "variant_fetcher"
DEFAULT_SIGNIFICANCE = ["Pathogenic", "Likely pathogenic"]
DEFAULT_ORGANISM_ID = 9606  # Homo sapiens

UNIPROT_SEARCH_URL = "https://rest.uniprot.org/uniprotkb/search"
EBI_VARIATION_URL = "https://www.ebi.ac.uk/proteins/api/variation/{accession}"

# 定位仓库根目录下的 schemas/（Monorepo 布局：modules/variant_fetcher/variant_fetcher/fetcher.py）
_SCHEMA_DIR = Path(__file__).resolve().parents[3] / "schemas"


class FetcherError(RuntimeError):
    """业务错误（如基因未找到、无 reviewed 条目），区别于网络/IO 异常。"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def resolve_accession(
    gene: str, organism_id: int, reviewed: bool = True
) -> tuple[Dict[str, Any], str]:
    """将基因符号解析为 reviewed 的 UniProt accession。

    返回 ``(entry_dict, uniprot_release)``；找不到时抛 :class:`FetcherError`。
    """
    query = f"gene_exact:{gene}"
    if reviewed:
        query += " AND reviewed:true"
    if organism_id:
        query += f" AND organism_id:{organism_id}"

    resp = requests.get(
        UNIPROT_SEARCH_URL,
        params={
            "query": query,
            "fields": "accession,id,gene_names,organism_name,sequence",
            "format": "json",
        },
        timeout=30,
        headers={"User-Agent": f"{MODULE_NAME}/0.1"},
    )
    resp.raise_for_status()
    uniprot_release = resp.headers.get("X-UniProt-Release", "")
    results = resp.json().get("results", [])
    if not results:
        raise FetcherError(
            f"未找到基因 {gene!r} 的 reviewed 条目 (organism_id={organism_id})"
        )
    return results[0], uniprot_release


def fetch_variations(accession: str) -> Dict[str, Any]:
    """拉取某 accession 的全部蛋白变异（含 ClinVar 临床意义）。"""
    url = EBI_VARIATION_URL.format(accession=accession)
    resp = requests.get(url, timeout=60, headers={"User-Agent": f"{MODULE_NAME}/0.1"})
    resp.raise_for_status()
    return resp.json()


def _first_hgvs_protein(feature: Dict[str, Any]) -> Optional[str]:
    for loc in feature.get("locations") or []:
        if isinstance(loc, dict) and str(loc.get("loc", "")).startswith("p."):
            return loc["loc"]
    return None


def _first_disease(feature: Dict[str, Any]) -> Optional[str]:
    for assoc in feature.get("association") or []:
        if isinstance(assoc, dict) and assoc.get("name"):
            return assoc["name"]
    return None


def filter_variants(
    features: Sequence[Dict[str, Any]],
    significance: Sequence[str],
    reviewed: bool = True,
) -> List[Dict[str, Any]]:
    """按临床意义 + (可选) UniProt 审编 过滤位点，输出契约化的 variant 记录。"""
    want = set(significance)
    out: List[Dict[str, Any]] = []
    for f in features:
        if not isinstance(f, dict):
            continue
        ft_id = f.get("ftId")
        if reviewed and not ft_id:
            continue
        cses = f.get("clinicalSignificances") or []
        matched = [c for c in cses if isinstance(c, dict) and c.get("type") in want]
        if not matched:
            continue

        sigs = list(dict.fromkeys(c.get("type") for c in matched))
        rec: Dict[str, Any] = {
            "position": int(f["begin"]),
            "clinical_significance": "/".join(sigs),
        }
        if ft_id:
            rec["feature_id"] = ft_id

        wildtype = f.get("wildType") or ""
        mutant = f.get("mutatedType") or f.get("alternativeSequence") or ""
        if wildtype:
            rec["wildtype"] = wildtype
        if mutant:
            rec["mutant"] = mutant

        hgvs = _first_hgvs_protein(f)
        if hgvs:
            rec["hgvs_protein"] = hgvs

        review_status = matched[0].get("reviewStatus")
        if review_status:
            rec["review_status"] = review_status

        disease = _first_disease(f)
        if disease:
            rec["disease"] = disease

        out.append(rec)
    return out


def validate(data: Dict[str, Any], schema_path: Optional[Path]) -> None:
    """用 SSOT 校验产出（jsonschema 缺失或 schema 文件找不到时跳过）。"""
    if schema_path is None:
        schema_path = _SCHEMA_DIR / "variant_input.schema.json"
    if jsonschema is None or not schema_path.exists():
        return
    with open(schema_path, encoding="utf-8") as fh:
        schema = json.load(fh)
    jsonschema.validate(instance=data, schema=schema)


def write_json_atomic(path: Path, obj: Any) -> None:
    """写临时文件后原子替换，并清理可能残留的旧目标文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def write_error(output_dir: Path, error: BaseException, exit_code: int = 1) -> Path:
    """写 error.json（符合 `schemas/error.schema.json`）。"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    err = {
        "schema_version": "1.0.0",
        "module_name": MODULE_NAME,
        "run_id": str(uuid.uuid4()),
        "exit_code": exit_code,
        "error_type": type(error).__name__,
        "error_message": str(error),
        "stack_trace": traceback.format_exc() or "",
        "failed_at_utc": _utcnow(),
    }
    path = output_dir / "error.json"
    write_json_atomic(path, err)
    return path


def run(
    gene: str,
    output_dir: Path,
    significance: Sequence[str],
    reviewed: bool = True,
    organism_id: int = DEFAULT_ORGANISM_ID,
    schema_path: Optional[Path] = None,
) -> Path:
    """执行「基因 → 致病位点」拉取，返回输出文件路径。"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    entry, uniprot_release = resolve_accession(gene, organism_id, reviewed)
    accession = entry["primaryAccession"]

    seq_info = entry.get("sequence") or {}
    sequence = seq_info.get("value")
    sequence_length = seq_info.get("length")
    if not sequence:
        raise FetcherError(f"未从 UniProt 获取到 {accession} 的序列（sequence）")

    payload = fetch_variations(accession)
    variants = filter_variants(payload.get("features", []), significance, reviewed)

    organism = entry.get("organism") or {}
    data: Dict[str, Any] = {
        "gene_symbol": gene,
        "uniprot_accession": accession,
        "sequence": sequence,
        "sequence_length": sequence_length,
        "entry_name": entry.get("uniProtkbId"),
        "protein_name": payload.get("proteinName"),
        "organism": {
            "taxid": organism.get("taxonId") or organism_id,
            "name": organism.get("scientificName") or "",
        },
        "filters": {
            "clinical_significance": list(significance),
            "reviewed": reviewed,
        },
        "source": {
            "uniprot_release": uniprot_release or None,
            "retrieved_at": _utcnow(),
            "api_url": EBI_VARIATION_URL.format(accession=accession),
        },
        "variants": variants,
    }

    validate(data, schema_path)

    out_path = output_dir / "variant_input.json"
    write_json_atomic(out_path, data)
    return out_path
