# drug-discovery-pipeline

基因突变 → 药物发现的自动化科研流水线（框架骨架）。

## 状态

当前仅为**框架骨架**，尚未实现任何实质性业务逻辑：

- `schemas/`：语言无关的 JSON Schema 数据契约（SSOT）。
- `contracts/python/`：契约的 Python 生成目标（由 `make generate-contracts` 生成）。
- `modules/`：各独立子项目，CLI 均为占位（`NotImplementedError`）。
- `workflows/Snakefile`：Snakemake 工作流骨架。
- `mock_bash_module/`：用于验证「契约语言无关」的非 Python 示例（占位）。

## 目录结构

详见 `plan.md`。

## 快速开始

安装与运行步骤详见 `plan.md` 的分步执行计划（Step 1 ~ Step 5）。
