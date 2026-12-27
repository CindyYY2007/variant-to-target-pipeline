# 项目计划：基因突变到药物发现的自动化科研流水线

## 当前交付进度

已接通四阶段 Web 和 Snakemake 批次执行、历史读取、配置快照、产物校验和失败停止。虚拟筛选与独立报告保留占位接口。真实 FoldX 运行和独立科学验证仍待验收。测试命令和运行证据见 [验收记录](docs/acceptance.md)。


## 1. 项目概述与架构范式 (Project Overview & Architecture)
本项目旨在构建一个模块化、可复现、真正支持多语言扩展的自动化科研流水线。
**核心架构范式：数据流驱动 (Dataflow) + 控制面与数据面分离 + Monorepo 多子项目**
1. **数据面 (Data Plane)**：模块间严禁通过消息队列或内存传递大文件。所有数据必须持久化到共享文件系统。模块间通过传递**文件路径 (URI/Path)** 进行通信。
2. **控制面 (Control Plane)**：使用 **Snakemake** 进行 DAG 编排。Snakemake 通过“文件是否生成”来隐式触发下游任务。
3. **多语言契约 (Language-Agnostic Contracts)**：数据契约的 Single Source of Truth (SSOT) 是 **JSON Schema**。各模块作为**独立的子项目**存在，通过 CLI 和 JSON 文件交互。

## 2. 技术栈与严格约束 (Tech Stack & Constraints)
- **编程语言**：Python ≥3.10 (作为原型与胶水语言，模块内部可替换为其他语言)
- **工作流编排**：Snakemake (v8+)
- **数据契约 (SSOT)**：JSON Schema (位于 `schemas/` 目录)
- **Python 契约实现**：Pydantic v2 (通过 `datamodel-code-generator` 生成，位于 `contracts/python/`)
- **CLI 构建**：Typer (Python) / `clap` (Rust) 等
- **环境固化**：必须提供 `Dockerfile` 或 `environment.yml`，固化 Python 版本与核心依赖
- **禁止事项**：
  - 禁止在 Manifest 中内联大文件内容。
  - 禁止在最终生成的 Python 契约代码中使用 `Any` 类型。
  - 禁止将易变元数据（如 UUID、时间戳）纳入 `input_hash` 计算。

## 3. 目录结构 (Monorepo 多子项目布局)
```text
drug-discovery-pipeline/
├── schemas/                 # 【核心】语言无关的 JSON Schema (SSOT)
│   ├── base_manifest.schema.json
│   ├── error.schema.json
│   ├── variant_input.schema.json          # 种子输入契约 (无溯源字段)
│   ├── structure_effect_scores.schema.json # 数据产物：逐突变 ΔΔG 分数
│   ├── prioritized_variants.schema.json    # 数据产物：排序变异清单
│   ├── structure_modeling_output.schema.json # 输出 Manifest (继承 base)
│   ├── target_output.schema.json            # 输出 Manifest (继承 base)
│   ├── target_assessment_scores.schema.json  # 数据产物：复筛三值评估分数
│   ├── target_assessment_output.schema.json  # 输出 Manifest (继承 base)
│   └── target_assessment_config.schema.json  # 评估计划 (YAML 的 schema)
├── contracts/               # 由 JSON Schema 自动生成的各语言代码
│   └── python/              # 生成的 Pydantic 模型 (models/) + 共享运行时 (runtime.py)
├── modules/                 # 独立子项目目录，每个模块语言/依赖独立
│   ├── variant_fetcher/     # 【已实现】基因 -> 致病位点 数据接入
│   ├── structure_modeling/  # 【已实现】WT 结构 + 逐突变 ΔΔG (FoldX)
│   ├── target_validation/   # 【已实现】ΔΔG 初筛 + 空间热点聚类
│   ├── target_assessment/   # 【已实现】可成药性/安全性/特异性三值评估 (复筛)
│   ├── webapp/              # 【已实现】本地网页控制台 (控制面)
│   ├── virtual_screening/   # 占位
│   ├── reporting/           # 占位
│   └── mock_bash_module/    # 非 Python 示例 (占位，依赖 jq)
├── workflows/               # Snakemake 工作流
├── tests/                   # 集成测试与契约测试
├── configs/                 # 运行配置 (YAML)
├── data/                    # 原始输入数据；data/sources/ 为离线数据快照
├── molecules/               # 化合物库 (虚拟筛选输入，待填充)
├── bin/foldx/               # FoldX 二进制接入目录 (学术许可，手动下载)
├── references/              # 调研笔记
├── outputs/                 # 运行时产出 (Git 忽略)
├── .gitignore               # 忽略 outputs/、contracts/、__pycache__、.snakemake/ 等
├── Dockerfile               # 【强制】固化运行环境，禁止留空
├── environment.yml          # 【强制】Conda 环境定义 (与 Dockerfile 二选一即可)
├── Makefile                 # 统一执行 schema 代码生成、测试等
└── README.md
```

## 4. 核心数据契约规范 (Data Contracts Specification)

### 4.1 契约分类原则
必须严格区分三类契约：
1. **种子输入契约 (Input Data)**：如 `variant_input`，仅包含业务数据，**不包含** `run_id`、`input_hash` 等溯源字段。
2. **数据产物 (Data Artifact)**：如 `structure_effect_scores`、`prioritized_variants`，模块产出的中间数据（逐突变分数、排序变异清单），**非 Manifest**、无 `run_id`/`input_hash`，由上游 Manifest 的 `outputs` 引用。
3. **输出产物契约 (Output Manifest)**：如 `structure_modeling_output`、`target_output`，继承 `base_manifest`，包含完整的溯源、校验和与指标信息。

### 4.2 基础输出 Manifest (`base_manifest.schema.json`)
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "required": ["schema_version", "module_name", "module_version", "run_id", "created_at_utc", "input_hash", "inputs_checksum", "input_manifests", "outputs", "parameters", "metrics"],
  "properties": {
    "schema_version": {"type": "string", "description": "遵循 SemVer，如 '1.0.0'"},
    "module_name": {"type": "string"},
    "module_version": {"type": "string"},
    "run_id": {"type": "string", "format": "uuid", "description": "由模块内部在启动时生成 (UUID v4)"},
    "created_at_utc": {"type": "string", "format": "date-time"},
    "input_hash": {
      "type": "string", 
      "description": "【关键计算公式】input_hash = SHA256( canonical_json({'checksums': inputs_checksum, 'parameters': parameters, 'module_version': module_version}) )。canonical_json 必须跨语言逐字节一致：键按字典序排序、紧凑分隔符(',', ':')、非 ASCII 转义为 \\uXXXX、禁止 NaN/Infinity。parameters 中的数值禁止使用浮点，一律用字符串或整数。绝不包含 run_id/created_at_utc。"
    },
    "inputs_checksum": {"type": "object", "additionalProperties": {"type": "string"}, "description": "模块实际消费的数据文件 SHA256；来自上游 manifest 的输入必须递归哈希其 outputs 引用的数据文件，而非哈希 manifest 文件本身"},
    "input_manifests": {"type": "object", "additionalProperties": {"type": "string"}, "description": "上游 Manifest 路径，Key 为角色名(如 'structure', 'library')"},
    "outputs": {"type": "object", "additionalProperties": {"type": "string"}},
    "parameters": {"type": "object", "description": "占位符，必须由子模块 Schema 显式覆盖为强类型"},
    "metrics": {"type": "object", "description": "占位符，必须由子模块 Schema 显式覆盖为强类型"}
  }
}
```

### 4.3 子模块 Schema 继承示例 (消除 `Any` 类型)
以 `target_output.schema.json` 为例，展示如何通过 `allOf` 继承并**显式覆盖**强类型字段：
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "allOf": [
    { "$ref": "base_manifest.schema.json" },
    {
      "type": "object",
      "properties": {
        "module_name": { "const": "target_validation" },
        "parameters": {
          "type": "object",
          "properties": {
            "evidence_threshold": { "type": "number" }
          },
          "required": ["evidence_threshold"],
          "additionalProperties": false
        },
        "metrics": {
          "type": "object",
          "properties": {
            "evidence_count": { "type": "integer" }
          },
          "required": ["evidence_count"],
          "additionalProperties": false
        }
      }
    }
  ]
}
```

### 4.4 失败产物契约 (`error.schema.json`)
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "required": ["schema_version", "module_name", "run_id", "exit_code", "error_type", "error_message", "failed_at_utc"],
  "properties": {
    "schema_version": {"type": "string", "description": "遵循 SemVer"},
    "module_name": {"type": "string"},
    "run_id": {"type": "string", "format": "uuid"},
    "exit_code": {"type": "integer"},
    "error_type": {"type": "string"},
    "error_message": {"type": "string"},
    "stack_trace": {"type": "string", "description": "跨语言通用，允许为空"},
    "failed_at_utc": {"type": "string", "format": "date-time"}
  }
}
```

### 4.5 种子输入契约 (`variant_input.schema.json`)
由 `variant_fetcher` 产出。无 `run_id`/`input_hash`，但含数据来源溯源：
- 标识：`gene_symbol`、`uniprot_accession`、`entry_name`、`protein_name`、`organism{ taxid, name }`
- 序列：`sequence`（canonical 氨基酸序列，来自 UniProtKB sequence.value）、`sequence_length`（与 sequence 长度交叉校验）；供下游 `structure_modeling` 做结构坐标映射/补全建模/野生型校验
- 过滤：`filters{ clinical_significance[], reviewed }`
- 溯源：`source{ uniprot_release, clinvar_version?, retrieved_at, api_url }`
- 位点列表：`variants[]`，每项含 `position`、`wildtype`、`mutant`、`hgvs_protein`、`feature_id`(VAR_xxxx)、`clinical_significance`、`review_status`、`disease`

### 4.6 其余契约（已实现）
完整定义见 `schemas/`，生成代码见 `contracts/python/contracts/models/`：
- **数据产物（非 Manifest，无 run_id/input_hash）**
  - `structure_effect_scores`：`structure_modeling` 产出的逐突变结构影响分数。
  - `prioritized_variants`：`target_validation` 初筛产出的排序变异清单。
  - `target_assessment_scores`：`target_assessment` 复筛产出的三值评估分数（positive/negative/unknown + coverage）。
- **输出 Manifest（继承 `base_manifest`）**
  - `structure_modeling_output`：`structure_modeling` 输出 Manifest。
  - `target_output`：`target_validation`（初筛）输出 Manifest，按局部 ΔΔG 筛选并排序。
  - `target_assessment_output`：`target_assessment`（复筛）输出 Manifest。
- **配置 schema（不生成代码，仅加载时校验）**
  - `target_assessment_config`：`target_assessment` 评估计划（`configs/target_assessment.yaml`）的 schema。

## 5. 模块接口、日志与 Snakemake 协同规范

### 5.1 共享契约依赖方式
`contracts/python/` 必须是一个包含 `pyproject.toml` 的独立本地包。各 Python 子项目在其 `pyproject.toml` 中通过 **Path Dependency** 引用它：
```toml
# modules/target_validation/pyproject.toml
[tool.poetry.dependencies]
contracts = { path = "../../contracts/python" }
```

### 5.2 原子写入与日志规范 (关键)
- **原子写入**：模块在生成 `manifest.json` 时，**必须先写入临时文件 `manifest.json.tmp`，成功后使用 `os.rename` 原子替换**。模块启动时，若发现目标目录存在旧的 `manifest.json`，应主动删除，防止失败重跑时残留过期文件。
- **日志统一**：模块内部**不要**自己写日志文件。所有详细日志、进度信息必须输出到 **`stderr`**。由 Snakemake 的 `log:` 指令统一捕获并重定向到文件。

### 5.3 Snakemake 多输入与日志落盘范例
```python
configfile: "configs/default.yaml"

rule virtual_screening:
    input:
        structure="outputs/structure_modeling/manifest.json",
        library="data/compound_library.sdf"
    output:
        manifest="outputs/virtual_screening/manifest.json"
    log:
        "outputs/virtual_screening/snakemake.log" # Snakemake 统一捕获 stderr
    params:
        out_dir="outputs/virtual_screening"
    shell:
        """
        run-virtual-screening \
          --input-manifest structure={input.structure} \
          --input-file library={input.library} \
          --output-dir {params.out_dir} \
          2> {log}
        """
```

### 5.4 数据接入模块 `variant_fetcher`（已实现）
定位：流水线最上游，**给出基因 → 自动拉取致病位点**，产出种子输入 `variant_input.json`（即 `target_validation` 的输入）。

- **输入（参数，非文件）**：`--gene`、`--significance`（默认 Pathogenic / Likely pathogenic）、`--include-unreviewed`（默认 false，即仅保留有 `ftId` 的 UniProt 已审编位点）、`--organism`（默认 9606 human）。
- **数据来源**：
  1. 解析基因 → reviewed accession：`rest.uniprot.org/uniprotkb/search`（`gene_exact:<GENE> AND reviewed:true AND organism_id:<taxid>`）。
  2. 拉取变异：`www.ebi.ac.uk/proteins/api/variation/<accession>`（含 ClinVar `clinicalSignificances`、`ftId`、`association`）。
- **过滤规则**：`clinicalSignificances[].type ∈ significance` 且 `ftId != null`（当 `reviewed=true` 时）。
- **成功/失败**：成功 exit 0 写 `variant_input.json`；失败 exit 1 写 `error.json`（不写 `variant_input.json`）。
- **可复现性**：UniProt/ClinVar 数据随时间变化，`source.retrieved_at` + `uniprot_release` 记录来源；下游 `input_hash` 应基于落盘文件内容计算，而非「今天的 API」。
- **独立性**：不依赖 `contracts/` 生成的 Pydantic，用 `jsonschema` 对 SSOT 运行时校验；单独子项目，可独立运行。
- **依赖注意**：Typer 0.12.x 与 Click ≥8.2 不兼容（`--help` 的 `make_metavar`、布尔次级 flag 均报错），故在 `pyproject.toml` 中约束 `click>=8.0,<8.2`。

### 5.5 已实现模块一览
- **`structure_modeling`**：消费 `variant_input.json`，获取野生型结构（AlphaFold DB 等）并逐突变计算 ΔΔG（FoldX），产出 `structure_modeling_output` Manifest + `structure_effect_scores` 数据产物。
- **`target_validation`**：消费 `variant_input.json` + `structure_effect_scores`，按 ΔΔG 阈值初筛并做空间热点聚类，产出 `target_output` Manifest + `prioritized_variants` 数据产物。
- **`webapp`**：本地网页控制台（控制面），输入基因名触发流水线并可视化各阶段状态与结果，不参与数据面契约。

### 5.6 复筛模块 `target_assessment`（已实现）
定位：在 `target_validation` 初筛之后，对留下的靶点做**可成药性 / 安全性 / 特异性**三值评估（复筛）。

- **输入**：`prioritized_variants.json`（gene 级评估）+ `structure_modeling` 的 manifest（site 级拿结构 PDB + scores 坐标）。
- **三值证据**：每个 assessor 给出 `positive` / `negative` / `unknown`；`unknown` = 无数据/无覆盖（**非否定**）。`coverage`（非 unknown 的权重占比）低于阈值时整体判 `insufficient_evidence`。
- **评估角度（assessor）**：gene 级 `druggability_ttd`（TTD）、`target_class_pfam`（Pfam 结构域）、`essentiality_depmap`（必需性）、`expression_gtex`（表达广度）、`paralogs_ensembl`（旁系同源）；site 级 `sasa`（Biopython 溶剂可及性）、`pocket`（fpocket，未接入 → unknown）。
- **组织方式**：代码只提供「名字 → 实现」的注册表；维度/权重/数据源在 `configs/target_assessment.yaml` 声明（YAML 是评估计划的主入口）。增删角度/调权重 = 改 YAML，不动编排代码。
- **数据源**：离线快照优先（`data/sources/*.json`，无快照 → unknown）；`DataSource` 抽象保留在线接口（`mode: online` 为预留）。
- **产出**：`target_assessment_output` Manifest + `target_assessment_scores` 数据产物（gene 分维度 + site 逐位点 + ranking）。

## 6. 分步执行计划 (Step-by-Step Execution Plan for Agent)

**已完成：**
- 数据接入 `variant_fetcher`：基因 → 致病位点（含参考序列），见 §5.4。
- 项目骨架与契约：目录结构、`schemas/`、`contracts/`（生成 Pydantic + `runtime.py`）、`Makefile`、`.gitignore` 已就位；`Dockerfile`/`environment.yml` 仍为基础占位（依赖未完全固化）。
- TDD 契约测试：`tests/` 覆盖 contracts / runtime / variant_fetcher / structure_modeling / target_validation / target_assessment / webapp。
- `structure_modeling`：WT 结构 + 逐突变 ΔΔG（FoldX），见 §5.5。
- `target_validation`：ΔΔG 初筛 + 空间热点聚类，见 §5.5。
- `target_assessment`：可成药性/安全性/特异性三值评估（复筛），见 §5.6。
- `webapp`：本地网页控制台，见 §5.5。

**待完成：**
- `mock_bash_module`：非 Python 示例仍为占位（验证契约语言无关）。
- `virtual_screening`：化合物库（`molecules/` 待填充）+ 对接 + 排序。
- `reporting`：汇总各阶段 Manifest，生成 HTML 报告。
- 端到端联调：补齐上述模块后 `snakemake --cores 1` 全链路跑通。

---
**给 Agent 的特别提示**：
- 牢记 `input_hash` 的规范 JSON 序列化公式，这是缓存正确性的基石；`canonical_json` 必须跨语言逐字节一致（字典序排序、紧凑分隔符、非 ASCII 转义、禁止浮点与 NaN）。
- 严格区分种子输入和输出 Manifest 的 Schema。
- `inputs_checksum` 哈希的是模块实际消费的数据文件内容，来自上游 manifest 的输入要递归到其 `outputs` 引用的文件，而非哈希 manifest 文件本身。
- 模块启动时清理旧 Manifest，输出时采用原子 rename。
- 日志全部走 stderr，交给 Snakemake 处理。
