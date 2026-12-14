"""口袋可成药性评估（site 级，依赖外部 fpocket 二进制）。

第一版未接入 fpocket -> 始终返回 unknown（无覆盖，非否定）。预留接口。
"""

from __future__ import annotations

from ..assessor import AssessContext, Assessor, AssessorResult, register, VERDICT_UNKNOWN


@register("pocket", level="site")
class Pocket(Assessor):
    def assess(self, ctx: AssessContext) -> AssessorResult:
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=VERDICT_UNKNOWN,
            score=None,
            confidence=0.0,
            evidence={"reason": "fpocket 未接入（预留接口），无口袋数据"},
        )
