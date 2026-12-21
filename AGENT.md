# AGENT.md

面向 AI 编程助手（Claude Code / Cursor / 其它 Agent）的项目说明。本文档让你理解本仓库的**架构约定**，并能安全地**自定义配置、扩展模块、修改代码**。动手前请先读完「核心约定」和「不要做的事」。

## 1. 项目是什么

一条「基因突变位点 → 候选药物靶点」的自动化科研流水线。输入基因名，依次跑：

```
variant_fetcher（变异拉取）
  → structure_modeling（结构建模，FoldX ΔΔG）
  → target_validation（靶点初筛 + 热点聚类）
  → target_assessment（靶点复筛：可成药性/安全性/特异性三值评估）
  → virtual_screening（虚拟筛选，占位）
  → reporting（报告，占位）
```

前 4 个模块已实现并有测试；`virtual_screening`、`reporting`、`mock_bash_module` 是占位。

## 2. 核心约定（必须遵守，不要破坏）

1. **模块独立**：`modules/<模块>/` 是独立子项目，各自有自己的 `pyproject.toml` 和 CLI 命令 `run-<模块>`。模块之间**只通过 JSON 文件路径通信**，**禁止**直接 `import` 别的模块（唯一的例外是公共的 `contracts` 包）。
2. **数据契约 SSOT**：模块间传的数据结构，先在 `schemas/*.schema.json` 定义 JSON Schema，再用 `datamodel-code-generator` 生成 Python 模型到 `contracts/python/contracts/models/`。**不要**手写 Pydantic 模型再导出 schema——顺序不能反。
3. **契约分三类**（见 `schemas/`）：
   - 种子输入（如 `variant_input`）：无 `run_id`/`input_hash`。
   - 数据产物（如 `prioritized_variants`、`assessment_scores`、`structure_effect_scores`）：模块产出的中间数据，无 `run_id`/`input_hash`，由上游 Manifest 的 `outputs` 引用。
   - 输出 Manifest（如 `structure_modeling_output`、`target_output`、`target_assessment_output`）：继承 `base_manifest`，带溯源字段。
4. **Manifest 通用字段**（`base_manifest`）：`schema_version`、`module_name`、`module_version`、`run_id`、`created_at_utc`、`input_hash`、`inputs_checksum`、`input_manifests`、`outputs`、`parameters`、`metrics`。
   - `input_hash` = SHA256 over 规范 JSON（键排序 + 紧凑分隔符 + 非 ASCII 转义），**只包含** 输入文件校验和 + `parameters` + `module_version`；**绝不包含** `run_id`/`created_at_utc` 等易变字段。
   - `parameters` 里的数值**禁止浮点**（一律字符串或整数），否则 `input_hash` 会跨语言不一致。
5. **per-gene 输出**：运行时产物放在 `outputs/<基因>/<阶段>/`（不是 `outputs/<阶段>/`）。webapp 与 Snakemake 都按此约定。改输出路径时记得三处同步：webapp 的 `runner.py`/`status.py`、`workflows/Snakefile`。
6. **三值证据**：`target_assessment` 的每个评估角度输出 `positive` / `negative` / `unknown`（unknown = 无数据，不是否定），加上 `score`（0~1，越高越适合作为靶点）和 `confidence`。
7. **外部二进制不入库**：`bin/foldx/*`、`bin/fpocket/*` 都被 `.gitignore` 忽略（只留各自 `README.md`）。它们是目标机器上手动下载/编译的，别把二进制 commit 进去。

## 3. 目录结构

```
schemas/            # JSON Schema（SSOT）
contracts/python/   # 生成的 Pydantic 模型 + 手写 runtime.py（canonical_json/input_hash/原子写等）
modules/<模块>/     # 每个模块：pyproject.toml + <模块>包（cli.py + 业务逻辑）
configs/            # default.yaml（Snakemake/variant_fetcher）+ target_assessment.yaml（复筛评估计划）
data/sources/       # 离线快照（*.json），由 scripts/build_sources.py 构建，Git 忽略
scripts/build_sources.py  # 构建 5 个离线快照（TTD/HPA/DepMap/Ensembl/Pfam）
workflows/Snakefile # Snakemake 编排（per-gene 输出）
tests/              # pytest 测试
outputs/            # 运行时产物（per-gene，Git 忽略）
bin/foldx/  bin/fpocket/  # 外部工具（二进制不提交）
```

## 4. 常用命令

```bash
make install             # 安装 contracts + 所有模块（pip install -e）
make generate-contracts  # 从 schemas/ 重新生成 Pydantic 模型
make test                # 跑全部测试（pytest）
python -m webapp         # 启动网页控制台（http://127.0.0.1:8000）
python scripts/build_sources.py all   # 重建离线快照
snakemake --cores 1      # 命令行跑流水线（基因在 configs/default.yaml）
```

各模块的 CLI：`run-variant-fetcher` / `run-structure-modeling` / `run-target-validation` / `run-target-assessment`。

## 5. 如何扩展

### 5.1 加一个新的评估角度（assessor，最常见）

评估角度是 `target_assessment` 里可插拔的「证据来源」。加一个只需三步：

1. **写 assessor 文件** `modules/target_assessment/target_assessment/assessors/<名字>.py`：

```python
from ..assessor import Assessor, AssessorResult, register, VERDICT_POSITIVE, VERDICT_UNKNOWN

@register("my_new_assessor", level="gene")   # level: "gene" 或 "site"
class MyAssessor(Assessor):
    def assess(self, ctx):
        # ctx 有 gene_symbol / uniprot_accession / sources / structure_path / site
        rec = ctx.sources["my_source"].fetch(ctx.gene_symbol)  # 查数据源
        if rec is None:
            return AssessorResult(assessor=self.name, level=self.level,
                                  verdict=VERDICT_UNKNOWN, score=None, confidence=0.0,
                                  evidence={"reason": "无数据"})
        ...
        return AssessorResult(assessor=self.name, level=self.level,
                              verdict=VERDICT_POSITIVE, score=0.8, confidence=0.8,
                              evidence={...}, sources=[{"name": "my_source", "version": "..."}])
```

- 注册表 `ASSESSORS` 会自动收录（`__init__.py` 里 `from . import assessors` 触发）。
- `gene` 级 assessor 跑一次；`site` 级逐位点跑。要读结构文件，用 `ctx.structure_path`（`site` 级用 `ctx.site.structure_path`/`ctx.site.location`）。

2. **在 `configs/target_assessment.yaml` 里启用**（维度 + 权重）：

```yaml
dimensions:
  druggability:
    - { assessor: my_new_assessor, weight: 0.5 }
sources:
  my_source: { mode: offline, path: my_source.json, version: "" }
```

3. **在 `modules/webapp/webapp/report.py` 加人话解读**（`_SENTENCE` 字典里加一条，把 verdict/evidence 翻译成一句中文）。

> 想加一个全新的数据源：在 `datasource.py` 里用 `OfflineJsonSource`（离线快照，缺文件→返回 None→unknown），离线/在线切换只改配置的 `mode`。

### 5.2 加一个新模块（新流水线阶段）

1. `modules/<模块>/`：`pyproject.toml`（poetry，依赖 `contracts` + `typer`，`[tool.poetry.scripts]` 注册 `run-<模块>`）+ `<模块>/cli.py`（Typer）+ 业务逻辑（参考 `target_validation` 的 `pipeline.py`/`manifest.py` 结构）。
2. `schemas/` 加输出契约（继承 `base_manifest`），`make generate-contracts` 生成模型。
3. `Makefile` 的 `install` 目标加一行 `pip install -e modules/<模块>`。
4. 若要进 webapp：`webapp/status.py` 的 `STAGES` 加一个 `Stage`，`runner.py` 加 `run_<模块>`，`main.py` 的 `_run_job` 加一个阶段。
5. `workflows/Snakefile` 加对应 rule（per-gene 路径 `outputs/{GENE}/<模块>/`）。

### 5.3 改配置

- **换基因 / 调阈值**：`configs/default.yaml`（`variant_fetcher.gene`、`target.ddg_threshold` 等，注意阈值是字符串）。
- **调复筛的评估方案**：`configs/target_assessment.yaml`——改维度、权重（0 = 停用）、`coverage_threshold`、数据源路径。改这些**不用改代码**。

## 6. 测试约定

- 测试在 `tests/`，`pytest` 一键跑（当前 65 个）。
- 输出是 per-gene 结构：测试里造数据用 `tmp_path / "<基因>" / "<阶段>" / ...`。
- 测 `status`/`runner` 时，用 `monkeypatch.setattr(status, "DEFAULT_OUTPUTS", tmp_path)` 隔离。
- `test_report.py` 测报告解读；`test_target_assessment.py` 测 assessor 注册表/聚合/端到端。

## 7. 不要做的事 / 常见坑

1. **不要**在模块间直接 import（除 `contracts`）。
2. **不要**手写 Pydantic 模型绕过 schema（契约 SSOT 在 `schemas/`）。
3. **不要**在 `parameters` 里用浮点；`input_hash` 计算不要引入 `run_id`/时间戳。
4. **不要** commit `bin/foldx/*`、`bin/fpocket/*`、`data/sources/*.json`、`outputs/`（都在 `.gitignore`）。
5. **click 版本坑**：typer 0.12.x 与 click ≥8.2 不兼容（`--flag/--no-flag` 和 `--help` 都会崩）。各模块 `pyproject.toml` 已 pin `click>=8.0,<8.2`，新模块记得也加上。
6. **路径解析坑**：`target_assessment` 的 assessor 在 `assessors/` 子包下，比其它模块多一层，项目根是 `Path(__file__).parents[4]`（不是 3）。fpocket 路径、schema 路径都按此解析。
7. **fpocket** 是外部二进制，没装时 `pocket` assessor 返回 unknown（不是报错）；要让它出结果，按 `bin/fpocket/README.md` 编译。
8. **多基因切换**：webapp 的 `?gene=` 参数 + `outputs/<基因>/` 是核心；改结果读取逻辑时，别把「当前基因」这个维度丢掉。

## 8. 快速自查清单（改完代码后）

- [ ] `make test` 全绿。
- [ ] 若改了 `schemas/`，跑过 `make generate-contracts`。
- [ ] 若加了 assessor，`configs/target_assessment.yaml` 里有对应条目，且 `webapp/report.py` 有对应人话解读。
- [ ] 若加了模块，`Makefile`、`webapp`、`Snakefile` 三处都接上了。
- [ ] 没把二进制/快照/outputs commit 进去。
