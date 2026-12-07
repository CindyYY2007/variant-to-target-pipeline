"""坐标映射 + QC：把 variant_input 的 ``position``（UniProt canonical 编号）映射到结构残基。

- 解析 PDB 首个 model，得到每条链的残基（resnum、单字母、B-factor=pLDDT）。
- 用 UniProt ``sequence`` 与链序列做全局比对，把 1-based ``position`` 映射到链残基索引。
- QC 标记：``covered`` / ``wildtype_match`` / ``plddt`` / ``in_disordered_region``。

注意：AlphaFold DB 模型一般已按 UniProt 1-based 编号（单链 A），全局比对会退化为恒等
映射；实验 PDB 常有信号肽/标签偏移，比对负责校正。已知局限：对「结构只解析了蛋白片段」
的情况，全局比对可能不理想，此时 ``wildtype_match`` 校验提供兜底告警。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from Bio.Align import PairwiseAligner
from Bio.Data.IUPACData import protein_letters_3to1
from Bio.PDB import PDBParser


@dataclass
class Residue:
    chain: str
    resnum: int
    aa: str
    bfactor: Optional[float]
    coord: Optional[tuple[float, float, float]] = None  # CA 坐标 (x, y, z)


@dataclass
class MappedVariant:
    position: int
    wildtype: str
    mutant: str
    feature_id: Optional[str]
    hgvs_protein: Optional[str]
    covered: bool = False
    wildtype_match: Optional[bool] = None
    plddt: Optional[float] = None
    in_disordered_region: bool = False
    chain: Optional[str] = None
    resnum: Optional[int] = None
    x: Optional[float] = None
    y: Optional[float] = None
    z: Optional[float] = None


def parse_structure(path: Path) -> Dict[str, List[Residue]]:
    """解析 PDB 首个 model，返回 ``{chain_id: [Residue, ...]}``（跳过 HETATM/水）。"""
    parser = PDBParser(QUIET=True)
    structure = parser.get_structure("model", str(path))
    chains: Dict[str, List[Residue]] = {}
    model = next(iter(structure), None)
    if model is None:
        return chains
    for chain in model:
        residues: List[Residue] = []
        for res in chain:
            if res.id[0] != " ":  # HETATM / 水
                continue
            one = protein_letters_3to1.get(res.resname.capitalize())
            if one is None:
                continue
            bfactor: Optional[float] = None
            coord: Optional[tuple[float, float, float]] = None
            ca = res.child_dict.get("CA")
            if ca is not None:
                bfactor = float(ca.get_bfactor())
                coord = tuple(float(v) for v in ca.get_coord())
            residues.append(Residue(chain=chain.id, resnum=res.id[1], aa=one, bfactor=bfactor, coord=coord))
        if residues:
            chains[chain.id] = residues
    return chains


def _map_position_to_chain(
    uni_sequence: str, residues: Sequence[Residue], position: int, aligner: PairwiseAligner
) -> Optional[int]:
    """把 1-based ``position`` 映射到 ``residues`` 的索引；未覆盖返回 None。"""
    chain_seq = "".join(r.aa for r in residues)
    alignments = aligner.align(uni_sequence, chain_seq)
    if not alignments:
        return None
    aln = alignments[0]
    q_blocks, t_blocks = aln.aligned
    qi = position - 1
    for (qs, qe), (ts, te) in zip(q_blocks, t_blocks):
        if qs <= qi < qe:
            return ts + (qi - qs)
    return None


def _make_aligner() -> PairwiseAligner:
    aligner = PairwiseAligner()
    aligner.mode = "global"
    aligner.match_score = 1
    aligner.mismatch_score = -1
    aligner.open_gap_score = -1
    aligner.extend_gap_score = -0.5
    return aligner


def map_variants(
    uni_sequence: str,
    structure_path: Path,
    variants: Sequence[Dict[str, Any]],
    plddt_threshold: int = 50,
) -> List[MappedVariant]:
    """对每个 variant 做映射 + QC，返回 :class:`MappedVariant` 列表。"""
    chains = parse_structure(Path(structure_path))
    aligner = _make_aligner()
    out: List[MappedVariant] = []
    for v in variants:
        position = int(v["position"])
        wt = v.get("wildtype") or ""
        mv = MappedVariant(
            position=position,
            wildtype=wt,
            mutant=v.get("mutant") or "",
            feature_id=v.get("feature_id"),
            hgvs_protein=v.get("hgvs_protein"),
        )
        best: Optional[tuple] = None  # (chain_id, Residue, index, wildtype_match)
        for chain_id, residues in chains.items():
            idx = _map_position_to_chain(uni_sequence, residues, position, aligner)
            if idx is None:
                continue
            r = residues[idx]
            match = (r.aa == wt) if wt else None
            # 优先选择 wildtype 匹配的那条链（同源多聚体时）
            if best is None or (match is True and best[3] is not True):
                best = (chain_id, r, idx, match)
        if best is not None:
            chain_id, r, idx, match = best
            mv.covered = True
            mv.chain = chain_id
            mv.resnum = r.resnum
            mv.wildtype_match = match
            mv.plddt = r.bfactor
            if r.coord is not None:
                mv.x, mv.y, mv.z = r.coord
            if r.bfactor is not None and r.bfactor < plddt_threshold:
                mv.in_disordered_region = True
        out.append(mv)
    return out
