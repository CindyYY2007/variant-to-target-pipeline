# variant-to-target-pipeline

一条**从「基因突变位点」到「候选药物靶点」的自动化科研流水线**。

输入一个基因名（如 `KRT14`），它自动完成：

```
基因 → ①变异拉取 → ②结构建模 → ③靶点初筛 → ④靶点复筛 → ⑤虚拟筛选(待) → ⑥报告(待)
```

前 4 步已实现：它会从 UniProt/ClinVar 拉出该基因的致病位点，预测每个位点的结构影响，筛出优先靶点，最后用**多源证据（数据库 + 结构口袋检测）**给出「这个靶点能不能成药、安全性如何、下一步往哪个方向成药」的判断，并在网页上以**置顶报告**的形式呈现。

## 核心特点

- **模块化**：每个步骤是一个独立子项目（`modules/`），通过 **JSON 文件路径**通信，互不 import，可单独开发/替换。
- **数据契约驱动**：模块间传什么数据，由 `schemas/` 里的 JSON Schema 统一约定（单一事实来源）。
- **多语言友好**：契约是语言无关的 JSON Schema，未来可用 Rust/Go 等实现任意模块。
- **可复现**：产物带校验和与来源溯源，Snakemake 编排 DAG。

## 快速上手

### 1. 装环境

完整环境使用 Python 3.12，依赖版本见 `constraints.txt`。

```bash
# 创建虚拟环境（可选但推荐）
python3 -m venv .venv
source .venv/bin/activate

# 安装所有模块（可编辑模式）
make install
```

也可以在仓库根目录运行 `conda env create -f environment.yml`。安装后运行 `make check-env` 检查模块、配置和外部依赖。

### 2. 准备两个外部工具（结构建模需要）

| 工具 | 用途 | 怎么装 |
|---|---|---|
| **FoldX** | 结构建模的 ΔΔG 打分引擎（学术许可） | 按 `bin/foldx/README.md` 下载，放入 `bin/foldx/` |
| **fpocket** | 复筛的「可成药口袋」检测（GPL 开源） | 按 `bin/fpocket/README.md` 源码编译，放入 `bin/fpocket/` |

> 没装 FoldX 时，「结构建模」阶段会失败；没装 fpocket 时，「口袋」这个评估角度会显示「无数据」，不影响其它评估。

### 3. 准备离线数据快照（复筛需要）

复筛阶段要查几个公开数据库。快照放在 `data/sources/`，用脚本一键构建：

```bash
python scripts/build_sources.py all
```

详见 `data/sources/README.md`（含每个数据源的下载地址和格式）。缺哪个快照，对应评估角度就显示「无数据」。

### 4. 启动网页控制台

```bash
python -m webapp
```

浏览器打开 <http://127.0.0.1:8000>，顶部输入基因名（如 `KRT14`），点「开始新实验」，就能看到：

- 流水线各阶段的实时进度；
- 一个**置顶的「分析报告」**：综合结论 + 可成药性/安全性逐条解读 + 成药方向建议 + 证据覆盖度；
- 下方各阶段的详细结果表（突变列表、ΔΔG、靶点排序、复筛评估）。

通过「已跑基因」和「实验批次」切换结果、日志和参数。旧目录中的结果显示为「历史实验（旧格式）」。

## 目录结构

```
schemas/            # 数据契约（JSON Schema，单一事实来源）
contracts/python/   # 契约生成的 Python 模型 + 共享运行时
modules/            # 各模块（独立子项目）
  variant_fetcher/      # ① 变异拉取
  structure_modeling/   # ② 结构建模（FoldX）
  target_validation/    # ③ 靶点初筛
  target_assessment/    # ④ 靶点复筛
  webapp/               # 网页控制台
  virtual_screening/    # ⑤ 占位
  reporting/            # ⑥ 占位
configs/            # 运行配置（default.yaml + target_assessment.yaml）
data/sources/       # 离线数据快照
workflows/          # Snakemake 工作流
tests/              # 测试
outputs/            # 运行产物（按基因分目录，Git 忽略）
```

## 各模块一句话

| 模块 | 做什么 |
|---|---|
| `variant_fetcher` | 基因 → 致病位点（Pathogenic/Likely pathogenic + UniProt 审编）+ 参考蛋白序列 |
| `structure_modeling` | 取野生型结构（AlphaFold），逐突变算 ΔΔG（FoldX） |
| `target_validation` | 按 ΔΔG 初筛排序 + 空间热点聚类 |
| `target_assessment` | 可成药性/安全性/特异性三值评估（positive/negative/unknown）+ 成药方向 |
| `webapp` | 本地网页控制台 |
| `virtual_screening` / `reporting` | 待实现（占位） |

## 命令行方式

不想用网页的话，也可以逐个模块跑（每个模块注册了全局命令）：

```bash
# ① 变异拉取
run-variant-fetcher --gene KRT14 --output-dir outputs/KRT14/variant_fetcher

# ② 结构建模（消费上一步）
run-structure-modeling --input outputs/KRT14/variant_fetcher/variant_input.json \
  --output-dir outputs/KRT14/structure_modeling

# ③ 靶点初筛
run-target-validation \
  --input outputs/KRT14/variant_fetcher/variant_input.json \
  --scores outputs/KRT14/structure_modeling/scores.json \
  --output-dir outputs/KRT14/target_validation

# ④ 靶点复筛
run-target-assessment \
  --input outputs/KRT14/target_validation/prioritized_variants.json \
  --structure-manifest outputs/KRT14/structure_modeling/manifest.json \
  --output-dir outputs/KRT14/target_assessment \
  --plan configs/target_assessment.yaml \
  --sources-dir data/sources
```

使用 Snakemake 预演或运行四阶段流程。省略 `GENE` 时使用 `configs/default.yaml` 中的基因。

```bash
make dry-run GENE=KRT14
make pipeline GENE=KRT14
```

## 测试与部署

```bash
make install-dev
make test
make generate-contracts
```

Docker Web 服务通过回环地址发布端口。请预先创建本地挂载目录。

```bash
docker build -t variant-to-target-pipeline .
docker run --rm -p 127.0.0.1:8000:8000 \
  -v "$PWD/outputs:/app/outputs" \
  -v "$PWD/configs:/app/configs:ro" \
  -v "$PWD/data/sources:/app/data/sources:ro" \
  -v "$PWD/bin/foldx:/app/bin/foldx:ro" \
  -v "$PWD/bin/fpocket:/app/bin/fpocket:ro" \
  variant-to-target-pipeline
```

- [架构](docs/architecture.md)
- [实验历史与复现](docs/experiments.md)
- [评估方法](docs/evaluation.md)
- [故障排查](docs/troubleshooting.md)
- [验收记录](docs/acceptance.md)
