"""打分引擎：``Scorer`` 抽象 + ``FoldXScorer`` 适配器（可插拔）。

FoldX BuildModel 工作流：
1. ``RepairPDB`` 修复 WT 结构一次。
2. ``BuildModel`` 依据 mutant-file 逐突变建模，ΔΔG 取自 ``Dif_*.fxout`` 的 ``total energy`` 列（按序号映射回突变）。
3. ΔΔG = 突变体稳定性 - WT 稳定性（正值 = 去稳定）。

可插拔：``runner`` 可注入，便于测试时 mock 掉对 ``foldx`` 二进制的调用；
后续 mCSM / DUET / Rosetta 只需新增实现 :class:`Scorer` 的适配器，不改调用方。
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Protocol, Sequence

from .mapper import MappedVariant

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FOLDX_LOCAL_DIR = PROJECT_ROOT / "bin" / "foldx"
FOLDX_LOCAL_BINARY = FOLDX_LOCAL_DIR / "foldx"


def resolve_foldx_binary(explicit: str = "foldx") -> str:
    """解析 FoldX 二进制路径。

    优先级：CLI 显式 ``--foldx-binary`` → 环境变量 ``FOLDX_BINARY`` → ``bin/foldx/foldx``
    → 默认 ``"foldx"``（交由 PATH 解析）。FoldX 为学术许可二进制，下载/接入见
    ``bin/foldx/README.md``。
    """
    if explicit and explicit != "foldx":
        return explicit
    env = os.environ.get("FOLDX_BINARY")
    if env:
        return env
    if FOLDX_LOCAL_BINARY.exists():
        return str(FOLDX_LOCAL_BINARY)
    return explicit


class ScorerError(RuntimeError):
    """打分引擎相关错误（二进制缺失、解析失败等）。"""


@dataclass
class ScoredVariant:
    position: int
    wildtype: str
    mutant: str
    feature_id: Optional[str]
    hgvs_protein: Optional[str]
    ddg: Optional[float]
    ddg_unit: str
    confidence: dict = field(default_factory=dict)
    location: Optional[dict] = None  # {chain, resnum, x, y, z}；未覆盖为 None


class Scorer(Protocol):
    engine: str
    engine_version: str

    def score(
        self, structure_path: Path, variants: Sequence[MappedVariant], work_dir: Path
    ) -> List[ScoredVariant]: ...


def mutant_string(v: MappedVariant) -> str:
    """FoldX 突变串：``{wt}{chain}{resnum}{mut}``，如 ``VA600E``（chain A res600 V→E）。

    FoldX ``individual_list.txt`` 格式为 ``<原始AA><链><残基号><突变AA>;``，链字母与 PDB
    一致（大写）。``_normalize`` 在回填 ΔΔG 时统一转小写，保证两侧匹配一致。
    """
    chain = (v.chain or "A").upper()
    return f"{v.wildtype}{chain}{v.resnum}{v.mutant}"


def _normalize(s: str) -> str:
    return s.replace(";", "").strip().lower()


def _find_dif(work_dir: Path) -> Optional[Path]:
    for p in sorted(work_dir.glob("Dif_*.fxout")):
        return p
    return None


def _parse_dif(dif_path: Path) -> dict[int, float]:
    """解析 FoldX ``Dif_*.fxout``，返回 ``{突变序号 N: ΔΔG}``。

    FoldX 5.1 BuildModel（batch 模式）的 Dif 文件格式：
    - 前几行是 banner 与 ``PDB file analysed`` / ``Output type`` 元信息；
    - 一行表头（首列 ``Pdb``，第二列 ``total energy``）；
    - 数据行首列是突变体文件名（如 ``…_Repair_1.pdb``），``total energy`` 即 ΔΔG；
    - 数据会重复两遍（两个相同块），按序号去重保留第一遍。
    """
    result: dict[int, float] = {}
    total_col: Optional[int] = None
    with open(dif_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            cols = line.split("\t")
            if not cols:
                continue
            if total_col is None:
                # 尚未找到表头：首列为 "Pdb" 的行即表头，定位 "total energy" 列
                if cols[0].strip().lower() != "pdb":
                    continue
                total_col = 1  # 默认第二列
                for i, name in enumerate(cols):
                    if name.strip().lower() == "total energy":
                        total_col = i
                        break
                continue
            m = re.search(r"_(\d+)\.pdb$", cols[0])
            if m is None:
                continue
            idx = int(m.group(1))
            try:
                ddg = float(cols[total_col])
            except (ValueError, IndexError):
                continue
            if idx not in result:  # 去重：保留第一遍
                result[idx] = ddg
    return result


class FoldXScorer:
    engine = "foldx"

    def __init__(
        self,
        binary: str = "foldx",
        version: str = "5.0",
        neighbor_distance: int = 8,
        runner: Optional[Callable[[List[str], Optional[str]], subprocess.CompletedProcess]] = None,
    ) -> None:
        self.binary = binary
        self.engine_version = version
        self.neighbor_distance = neighbor_distance
        self._runner = runner or self._default_runner

    @staticmethod
    def _default_runner(cmd: List[str], cwd: Optional[str] = None) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)

    def _run(self, cmd: List[str], cwd: Optional[str] = None) -> None:
        try:
            proc = self._runner(cmd, cwd)
        except FileNotFoundError as exc:
            raise ScorerError(
                f"未找到 FoldX 二进制（{self.binary}）。请下载 FoldX（连同 rotabase.txt）放入 "
                f"bin/foldx/，或设置环境变量 FOLDX_BINARY 指向可执行文件。详见 bin/foldx/README.md。"
                f"原始错误：{exc}"
            ) from exc
        if proc.returncode != 0:
            raise ScorerError(f"foldx 失败 ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")

    @staticmethod
    def _confidence(v: MappedVariant) -> dict:
        return {
            "plddt": v.plddt,
            "covered": v.covered,
            "wildtype_match": v.wildtype_match,
            "in_disordered_region": v.in_disordered_region,
        }

    @staticmethod
    def _location(v: MappedVariant) -> Optional[dict]:
        if not v.covered or v.resnum is None or v.x is None or v.y is None or v.z is None:
            return None
        return {
            "chain": v.chain or "A",
            "resnum": v.resnum,
            "x": v.x,
            "y": v.y,
            "z": v.z,
        }

    def score(
        self, structure_path: Path, variants: Sequence[MappedVariant], work_dir: Path
    ) -> List[ScoredVariant]:
        structure_path = Path(structure_path).resolve()
        work_dir = Path(work_dir).resolve()
        work_dir.mkdir(parents=True, exist_ok=True)

        runnable = [
            v
            for v in variants
            if v.covered and v.wildtype and v.mutant and v.wildtype_match is not False
        ]
        ddg_by_index: dict[int, float] = {}
        if runnable:
            repaired_name = structure_path.stem + "_Repair.pdb"
            # FoldX 5.x 只接受裸文件名并在 cwd 中查找（带目录的路径会被剥掉），
            # 故 RepairPDB 在结构所在目录运行，BuildModel 在 work_dir 运行。
            self._run(
                [
                    self.binary,
                    "--command=RepairPDB",
                    f"--pdb={structure_path.name}",
                    f"--output-dir={work_dir.name}",
                ],
                cwd=str(structure_path.parent),
            )
            mutant_file = work_dir / "individual_list.txt"
            mutant_file.write_text(
                "\n".join(mutant_string(v) + ";" for v in runnable) + "\n", encoding="utf-8"
            )
            self._run(
                [
                    self.binary,
                    "--command=BuildModel",
                    f"--pdb={repaired_name}",
                    f"--mutant-file={mutant_file.name}",
                    "--output-dir=.",
                ],
                cwd=str(work_dir),
            )
            dif = _find_dif(work_dir)
            if dif is not None:
                ddg_by_index = _parse_dif(dif)

        # 序号 N（Dif 行序）↔ runnable[N-1]：按 mutant_string 回填 ΔΔG
        ddg_by_mutant: dict[str, float] = {}
        for i, v in enumerate(runnable, start=1):
            if i in ddg_by_index:
                ddg_by_mutant[_normalize(mutant_string(v))] = ddg_by_index[i]

        scored: List[ScoredVariant] = []
        for v in variants:
            ddg: Optional[float] = None
            if v in runnable:
                ddg = ddg_by_mutant.get(_normalize(mutant_string(v)))
            scored.append(
                ScoredVariant(
                    position=v.position,
                    wildtype=v.wildtype,
                    mutant=v.mutant,
                    feature_id=v.feature_id,
                    hgvs_protein=v.hgvs_protein,
                    ddg=ddg,
                    ddg_unit="kcal/mol",
                    confidence=self._confidence(v),
                    location=self._location(v),
                )
            )
        return scored


def build_scorer(engine: str, binary: str = "foldx", neighbor_distance: int = 8) -> Scorer:
    if engine == "foldx":
        return FoldXScorer(binary=resolve_foldx_binary(binary), neighbor_distance=neighbor_distance)
    raise ScorerError(f"打分引擎 {engine!r} 尚未实现（当前仅支持 foldx）")
