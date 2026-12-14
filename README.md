# drug-discovery-pipeline

基因突变 → 药物发现的自动化科研流水线。

核心架构：**数据流驱动 (Dataflow) + 控制面/数据面分离 + Monorepo 多子项目**。模块间通过 JSON 文件（路径）通信，Snakemake 编排 DAG；数据契约以 JSON Schema 为 SSOT，支持多语言扩展。详见 `plan.md`。

## 当前状态

- ✅ **`variant_fetcher`（已实现）**：给出基因 → 自动从 UniProt/ClinVar 拉取致病位点，并附带参考蛋白氨基酸序列。
- ✅ **`structure_modeling`（已实现）**：获取野生型结构 + 逐突变局部结构影响预测（ΔΔG），打分引擎为 FoldX（需自行下载二进制，见下文）。
- ✅ **`target_validation`（已实现）**：基于 ΔΔG 的初筛 + 空间热点聚类，产出优先位点/靶点清单。
- ✅ **`target_assessment`（已实现）**：对初筛后的靶点做可成药性/安全性/特异性三值评估（复筛），离线数据快照见 `data/sources/README.md`。
- ✅ **`webapp`（已实现）**：本地网页控制台，输入基因名并可视化通报流水线状态与结果。
- ⏳ 其余模块（`virtual_screening` / `reporting`）为**框架占位**，CLI 抛 `NotImplementedError`。

## 目录结构

```
schemas/          # 语言无关的 JSON Schema 数据契约（SSOT）
contracts/python/ # 契约的 Python 生成目标 + 共享运行时（runtime.py）
bin/foldx/        # FoldX 二进制接入目录（README.md 含下载说明）
modules/          # 独立子项目（每个模块语言/依赖独立）
  variant_fetcher/    # 已实现：基因 → 致病位点（含蛋白序列）
  structure_modeling/ # 已实现：WT 结构 + 逐突变 ΔΔG
  target_validation/  # 已实现：ΔΔG 初筛 + 空间热点聚类
  target_assessment/  # 已实现：可成药性/安全性/特异性三值评估（复筛）
  webapp/             # 已实现：本地网页控制台（控制面）
  virtual_screening/  # 占位
  reporting/          # 占位
  mock_bash_module/   # 非 Python 示例（占位，验证契约语言无关）
molecules/        # 化合物库（虚拟筛选输入，待填充）
references/       # 调研笔记
data/sources/     # target_assessment 的离线数据快照（下载说明见其 README）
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

### 网页控制台（Web UI）

提供本地网页，输入基因名并可视化通报流水线各阶段状态与结果。

**运行方法：**

```bash
# 进入项目根目录，启动本地服务（默认 http://127.0.0.1:8000）
python -m webapp
# 或
uvicorn webapp.main:app --reload
```

**使用指南：**

1. 浏览器打开 <http://127.0.0.1:8000>。
2. 顶部输入框填入基因名（如 `KRT14`），点击「运行」。
3. 页面展示 5 个流水线阶段：变异拉取 → 靶点验证 → 结构建模 → 虚拟筛选 → 报告。
   - 已实现的「变异拉取 / 结构建模」实时显示「运行中 / 完成 / 失败」；
   - 未实现的阶段显示灰色「未实现」。
4. 顶部「已完成」摘要显示 `outputs/` 下已完成的**基因及其完成阶段**。
5. 完成后，下方展示「致病突变列表」与「结构影响（ΔΔG）」两张结果表；若某阶段失败，「错误信息」面板会显示具体原因。
6. 点击「清空 outputs」可一键清空所有产物，重新开始。

**FoldX 依赖：** 结构建模的打分引擎使用 FoldX（学术许可，无法自动下载）。请按 `bin/foldx/README.md` 的说明下载并放入 `bin/foldx/`（含 `foldx` 可执行文件与 `rotabase.txt`），否则「结构建模」阶段会因缺少二进制而失败。

### 命令行运行 variant_fetcher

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

产出 `outputs/variant_fetcher/variant_input.json`（符合 `schemas/variant_input.schema.json`）。

### 命令行运行 structure_modeling

```bash
# 消费上一步产物，取 WT 结构并逐突变算 ΔΔG
run-structure-modeling \
  --input outputs/variant_fetcher/variant_input.json \
  --output-dir outputs/structure_modeling
```

### 端到端工作流

```bash
snakemake --cores 1
```

> 注：`virtual_screening` / `reporting` 尚未实现，端到端目前只能跑通前半段（变异 → 结构 → 靶点初筛）。

完整的分步执行计划见 `plan.md` §6。
