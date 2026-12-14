"""导入全部 assessor 以触发自动注册（``@register`` 装饰器在 import 时执行）。"""

from . import (  # noqa: F401
    druggability_ttd,
    essentiality_depmap,
    expression_gtex,
    paralogs_ensembl,
    pocket,
    sasa,
    target_class_pfam,
)
