"""跨模块共享的运行时工具（与生成的 Pydantic 模型解耦，手写、纳入版本控制）。

这些函数实现契约层 `base_manifest.schema.json` 规定的通用逻辑：
- ``canonical_json``：跨语言逐字节一致的 JSON 序列化（``input_hash`` 的基石）。
- ``compute_input_hash``：SHA256 over canonical_json。
- ``sha256_file`` / ``write_json_atomic`` / ``write_error``：文件哈希、原子写、失败产物。

约定（务必遵守）：
- ``input_hash`` 绝不包含 ``run_id`` / ``created_at_utc`` 等易变元数据。
- ``parameters`` 中的数值禁止浮点（一律 integer / string），该约束由各子模块 schema 的
  强类型字段保证，这里不额外猜测。
"""

from __future__ import annotations

import hashlib
import json
import os
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


def canonical_json(obj: Any) -> str:
    """返回跨语言逐字节一致的 JSON 字符串。

    规则：键按字典序排序（``sort_keys=True``，递归生效）、紧凑分隔符 ``(',', ':')``、
    非 ASCII 转义为 ``\\uXXXX``（``ensure_ascii=True``）、禁止 NaN/Infinity
    （``allow_nan=False``）。数值的浮点与否由调用方保证（``parameters`` 禁浮点）。
    """
    return json.dumps(
        obj,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def compute_input_hash(
    inputs_checksum: Mapping[str, str],
    parameters: Mapping[str, Any],
    module_version: str,
) -> str:
    """按契约公式计算 ``input_hash``。

    ``input_hash = SHA256(canonical_json({'checksums': inputs_checksum,
    'parameters': parameters, 'module_version': module_version}))``。
    """
    payload = {
        "checksums": inputs_checksum,
        "parameters": parameters,
        "module_version": module_version,
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    """计算文件内容的 SHA256 十六进制摘要（流式读取，不占内存）。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json_atomic(path: str | Path, obj: Any) -> None:
    """同目录原子替换，写入失败时保留上次有效文件。"""
    from tempfile import NamedTemporaryFile

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as fh:
        tmp = Path(fh.name)
        try:
            json.dump(obj, fh, ensure_ascii=False, indent=2, allow_nan=False)
            fh.write("\n")
            fh.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def utcnow_iso() -> str:
    """当前 UTC 时间的 ISO8601 字符串（含时区）。"""
    return datetime.now(timezone.utc).isoformat()


def write_error(
    output_dir: str | Path,
    module_name: str,
    error: BaseException,
    exit_code: int = 1,
) -> Path:
    """写 ``error.json``（符合 ``schemas/error.schema.json``），返回其路径。"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    err = {
        "schema_version": "1.0.0",
        "module_name": module_name,
        "run_id": str(uuid.uuid4()),
        "exit_code": exit_code,
        "error_type": type(error).__name__,
        "error_message": str(error),
        "stack_trace": traceback.format_exc() or "",
        "failed_at_utc": utcnow_iso(),
    }
    path = output_dir / "error.json"
    write_json_atomic(path, err)
    return path
