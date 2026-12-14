"""target_assessment 模块：对初筛后的靶点做可成药性/安全性/特异性三值评估（复筛）。"""

__version__ = "0.1.0"

from . import assessors  # noqa: E402,F401 - 触发 assessor 自动注册（@register 在 import 时执行）
