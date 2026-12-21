# 离线数据快照：构建方式与格式

`target_assessment` 的评估数据来自若干公开数据库。快照统一放在本目录（`data/sources/`），
每个源一个 JSON 文件：**顶层是一个对象，按标识符索引**（gene symbol 或 UniProt accession）。
加载器读不到文件、或读不到某个 key 时，对应 assessor 返回 **unknown**（无覆盖，而非否定）。

## 一键构建

原始下载文件放在子目录里，用脚本 `scripts/build_sources.py` 转成 JSON：

```bash
# 转换 TTD / HPA / DepMap（本地，快）
python scripts/build_sources.py ttd hpa depmap
# 拉取 Ensembl 旁系同源（联网，约 20 分钟，逐基因调 REST）
python scripts/build_sources.py ensembl
# 全部
python scripts/build_sources.py all
```

原始文件位置（脚本按此约定读取）：

```
data/sources/
├── ttd/P1-01-TTD_target_download.txt      # TTD target 文件（字段逐行格式）
├── HPA/normal_ihc_data.tsv.zip            # HPA 蛋白表达（IHC）
├── DepMap/CRISPRGeneEffect.csv            # DepMap CRISPR 基因效应矩阵
└── <生成的 JSON>
```

## 当前状态

| 文件 | 状态 | 说明 |
|---|---|---|
| `ttd.json` | ✅ 已生成 | 从 TTD target 文件聚合（gene → target_id / highest_status / n_drugs） |
| `gtex_expression.json` | ✅ 已生成 | 从 HPA IHC 文件（gene → 检出组织数 / 组织总数） |
| `depmap_essentiality.json` | ✅ 已生成 | 从 DepMap（gene → essential / nonessential，按中位 Chronos < -0.5） |
| `ensembl_paralogs.json` | ✅ 已生成 | `scripts/build_sources.py ensembl`（BioMart 按染色体分块 + protein_coding 过滤） |
| `target_class.json` | ✅ 已生成 | 从 Pfam `Pfam-A.regions.tsv.gz`（Swiss-Prot `[OPQ]` 6 字符过滤 → Pfam 结构域） |

> 说明：`gtex_expression.json` 实际用的是 HPA **IHC 蛋白表达**（覆盖 ~13k 基因），而非 RNA；
> 如需 RNA 覆盖更全（~20k 基因），可改用 HPA 的 `rna_tissue_consensus.tsv` 后重跑脚本。

## 各源格式（生成结果的字段约定）

- `ttd.json`：`{"KRT14": {"target_id": "T47101", "highest_status": "preclinical", "n_drugs": 2}}`
  - `highest_status` ∈ `approved` / `clinical` / `preclinical` / `target_only`（由 TTD `TARGTYPE` 归一化）。
- `gtex_expression.json`：`{"KRT14": {"n_tissues_expressed": 8, "n_tissues_total": 60}}`
- `depmap_essentiality.json`：`{"KRT14": {"essentiality": "nonessential"}}`
- `ensembl_paralogs.json`：`{"KRT14": {"n_paralogs": 68, "top_identity": 0.84}}`
- `target_class.json`：`{"P02533": {"pfam_domains": ["PF00038"]}}`（key = Swiss-Prot accession）

## 缺失即 unknown

缺哪个文件、或文件里查不到某个 key，对应评估角度就是 `unknown`；全部补齐后
`run-target-assessment` 的 coverage 才会趋近 100%。
