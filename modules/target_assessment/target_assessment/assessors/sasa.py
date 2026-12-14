"""溶剂可及表面积评估（site 级，Biopython Shrake-Rupley）。

位点残基暴露 -> positive（可及、易结合）；埋藏 -> negative；无结构/无映射/无 Biopython -> unknown。
"""

from __future__ import annotations

from pathlib import Path

from ..assessor import (
    AssessContext,
    Assessor,
    AssessorResult,
    register,
    VERDICT_NEGATIVE,
    VERDICT_POSITIVE,
    VERDICT_UNKNOWN,
)

try:
    from Bio.PDB import PDBParser
    from Bio.PDB.SASA import ShrakeRupley

    _BIOPYTHON = True
except ImportError:  # pragma: no cover - 可选依赖
    _BIOPYTHON = False

EXPOSED_THRESHOLD = 0.25  # 相对 SASA >= 此值判「暴露」

# 参考「最大溶剂可及表面积」(Tien et al. 2013，Å²)，用于相对 SASA 归一化。
# Biopython ShrakeRupley 只给绝对 sasa，不给 sasa_max，故需要此表。
MAX_SASA = {
    "ALA": 121.0, "ARG": 265.0, "ASN": 187.0, "ASP": 187.0, "CYS": 148.0,
    "GLN": 214.0, "GLU": 214.0, "GLY": 97.0, "HIS": 216.0, "ILE": 195.0,
    "LEU": 191.0, "LYS": 230.0, "MET": 203.0, "PHE": 228.0, "PRO": 154.0,
    "SER": 143.0, "THR": 163.0, "TRP": 264.0, "TYR": 255.0, "VAL": 165.0,
}


@register("sasa", level="site")
class Sasa(Assessor):
    def assess(self, ctx: AssessContext) -> AssessorResult:
        if ctx.site is None:
            return self._unknown("无位点上下文")
        if not _BIOPYTHON:
            return self._unknown("Biopython 未安装")
        if not ctx.site.structure_path or not Path(ctx.site.structure_path).exists():
            return self._unknown("无结构文件")
        loc = ctx.site.location
        if not loc or not loc.get("resnum"):
            return self._unknown("该位点未映射到结构残基")

        try:
            rel_sasa = self._compute_rel_sasa(ctx.site.structure_path, loc)
        except Exception as exc:  # noqa: BLE001 - 计算失败降级为 unknown
            return self._unknown(f"SASA 计算失败：{exc}")

        if rel_sasa is None:
            return self._unknown("未能在结构中定位残基")

        verdict = VERDICT_POSITIVE if rel_sasa >= EXPOSED_THRESHOLD else VERDICT_NEGATIVE
        score = min(1.0, max(0.0, rel_sasa))  # 粗略映射：越高越暴露
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=verdict,
            score=score,
            confidence=0.85,
            evidence={
                "relative_sasa": rel_sasa,
                "chain": loc.get("chain"),
                "resnum": loc.get("resnum"),
            },
            sources=[{"name": "structure", "version": ""}],
        )

    def _unknown(self, reason: str) -> AssessorResult:
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=VERDICT_UNKNOWN,
            score=None,
            confidence=0.0,
            evidence={"reason": reason},
        )

    @staticmethod
    def _compute_rel_sasa(pdb_path: str, loc: dict):
        parser = PDBParser(QUIET=True)
        structure = parser.get_structure("s", pdb_path)
        model = structure[0]
        sr = ShrakeRupley()
        sr.compute(model, level="R")
        chain_id = loc.get("chain")
        resnum = int(loc["resnum"])
        chain = model[chain_id] if chain_id in model else None
        if chain is None:
            return None
        # Biopython 残基 id 是 (hetatm, resseq, icode) 元组，按 resseq 匹配
        residue = next((res for res in chain if res.id[1] == resnum), None)
        if residue is None:
            return None
        max_sasa = MAX_SASA.get(residue.resname)
        if not max_sasa:
            return None
        return float(residue.sasa) / max_sasa
