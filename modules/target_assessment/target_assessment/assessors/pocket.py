"""口袋可成药性评估（gene 级，依赖外部 fpocket 二进制）。

用 fpocket 在野生型结构上检测口袋，取最高 druggability score：
- score >= 阈值 → positive（有可成药口袋）
- score <  阈值 → negative（无可成药口袋）
- 无结构 / fpocket 未装 / 运行失败 → unknown
"""

from __future__ import annotations

import subprocess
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

# fpocket 二进制：优先取项目内 bin/fpocket/fpocket，回退到 PATH 里的 fpocket
# 注意：本文件在 assessors/ 子包下，比其它模块多一层，项目根是 parents[4]
_FPOCKET = Path(__file__).resolve().parents[4] / "bin" / "fpocket" / "fpocket"
_DRUGGABLE_THRESHOLD = 0.3  # drug_score >= 此值判「有可成药口袋」


@register("pocket", level="gene")
class Pocket(Assessor):
    def assess(self, ctx: AssessContext) -> AssessorResult:
        structure = ctx.structure_path
        if not structure or not Path(structure).exists():
            return self._unknown("无结构文件")

        fpocket = str(_FPOCKET) if _FPOCKET.exists() else "fpocket"
        try:
            out = subprocess.run(
                [fpocket, "-f", structure, "-d"],
                capture_output=True,
                text=True,
                timeout=300,
            )
        except FileNotFoundError:
            return self._unknown("fpocket 未安装")
        except Exception as exc:  # noqa: BLE001 - 运行异常降级为 unknown
            return self._unknown(f"fpocket 异常：{exc}")
        if out.returncode != 0:
            return self._unknown(f"fpocket 运行失败：{out.stderr.strip()[:100]}")

        max_score = self._max_drug_score(out.stdout)
        if max_score is None:
            return self._unknown("未检测到口袋")

        verdict = VERDICT_POSITIVE if max_score >= _DRUGGABLE_THRESHOLD else VERDICT_NEGATIVE
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=verdict,
            score=min(1.0, max_score),
            confidence=0.8,
            evidence={"max_drug_score": round(max_score, 4), "threshold": _DRUGGABLE_THRESHOLD},
            sources=[{"name": "fpocket", "version": ""}],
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
    def _max_drug_score(stdout: str):
        """解析 fpocket -d 输出，返回所有口袋中最大的 drug_score（无口袋返回 None）。

        输出格式：首行表头（cav_id drug_score ...），随后每行一个口袋。
        """
        best = None
        for line in stdout.splitlines():
            cols = line.split()
            if len(cols) < 2:
                continue
            try:
                int(cols[0])  # cav_id，跳过表头行
                score = float(cols[1])  # drug_score
            except ValueError:
                continue
            if best is None or score > best:
                best = score
        return best
