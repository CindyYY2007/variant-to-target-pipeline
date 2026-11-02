# drug-discovery-pipeline

基因突变 → 药物发现的自动化科研流水线。

核心架构：**数据流驱动 (Dataflow) + 控制面/数据面分离 + Monorepo 多子项目**。模块间通过 JSON 文件（路径）通信，Snakemake 编排 DAG；数据契约以 JSON Schema 为 SSOT，支持多语言扩展。详见 `plan.md`。

## 当前状态

- ✅ **`variant_fetcher`（已实现）**：给出基因 → 自动从 UniProt/ClinVar 拉取致病位点。
- ⏳ 其余模块（`target_validation` / `structure_modeling` / `virtual_screening` / `reporting`）为**框架占位**，CLI 抛 `NotImplementedError`。

## 目录结构

```
schemas/          # 语言无关的 JSON Schema 数据契约（SSOT）
contracts/python/ # 契约的 Python 生成目标（make generate-contracts 生成）
modules/          # 独立子项目（每个模块语言/依赖独立）
  variant_fetcher/    # 已实现：基因 → 致病位点
  target_validation/  # 占位
  structure_modeling/ # 占位
  virtual_screening/  # 占位
  reporting/          # 占位
  mock_bash_module/   # 非 Python 示例（占位，验证契约语言无关）
workflows/Snakefile    # Snakemake 工作流
configs/default.yaml   # 运行配置
tests/                 # 测试
```

## 快速开始

### 安装

```bash
# 安装共享契约包与各模块（可编辑模式）
make install
```

### 运行 variant_fetcher

```bash
# 拉取 KRT14 的 Pathogenic / Likely pathogenic 且 UniProt 已审编位点
run-variant-fetcher --gene KRT14 --output-dir outputs/variant_fetcher

# 等价地，指定物种与临床意义白名单
run-variant-fetcher \
  --gene KRT14 \
  --organism 9606 \
  --significance Pathogenic \
  --significance "Likely pathogenic" \
  --output-dir outputs/variant_fetcher
```

产出 `outputs/variant_fetcher/variant_input.json`（符合 `schemas/variant_input.schema.json`），作为下游 `target_validation` 的种子输入。

### 端到端工作流

```bash
snakemake --cores 1
```

完整的分步执行计划见 `plan.md`（Step 0 ~ Step 5）。
