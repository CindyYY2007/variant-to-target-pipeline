const STATUS_LABEL = {
  skipped: "已跳过", timeout: "超时", interrupted: "中断", legacy: "历史实验（旧格式）",
  done: "完成",
  running: "运行中",
  failed: "失败",
  pending: "待运行",
  not_implemented: "未实现",
};
const STATUS_ICON = {
  skipped: "—", timeout: "⌛", interrupted: "⚠",
  done: "✅",
  running: "⏳",
  failed: "❌",
  pending: "○",
  not_implemented: "⬜",
};

// 当前查看的基因（null = 尚未查看任何基因）
let currentGene = null;

let execution = null;
let revision = 0;
const byId = id => document.getElementById(id);

function query() {
  const params = new URLSearchParams();
  if (currentGene) params.set("gene", currentGene);
  if (execution) params.set("execution_id", execution);
  return params.toString();
}

async function get(url) {
  const resp = await fetch(url);
  if (!resp.ok) throw new Error((await resp.json()).detail || "读取失败");
  return resp.json();
}

function choose(gene, id = null) {
  currentGene = gene;
  execution = id;
  byId("run-detail").hidden = true;
  byId("run-info").textContent = "读取中…";
  renderResults({});
  renderStages([]);
  renderSummary(null, []);
  tick();
}

function label(s) {
  return STATUS_LABEL[s] || s;
}

function renderStages(stages) {
  const container = document.getElementById("stages");
  container.innerHTML = "";
  stages.forEach((s) => {
    const el = document.createElement("div");
    el.className = "stage stage-" + s.status;
    const icon = STATUS_ICON[s.status] || "○";
    el.innerHTML =
      '<span class="icon">' + icon + "</span>" +
      '<span class="name">' + s.name + "</span>" +
      '<span class="status-label">' + label(s.status) + "</span>";
    container.appendChild(el);
  });
}

function renderSummary(summary, stages) {
  const el = document.getElementById("summary");
  if (!summary || !summary.gene || !summary.done_stages || !summary.done_stages.length) {
    el.className = "summary empty-summary";
    el.textContent = "当前基因下暂无已完成阶段";
    return;
  }
  el.className = "summary";
  const nameOf = {};
  stages.forEach((s) => {
    nameOf[s.id] = s.name;
  });
  const doneNames = summary.done_stages.map((id) => nameOf[id] || id);
  el.innerHTML =
    '<span class="done-tag">已完成</span> 基因 <strong>' +
    summary.gene +
    "</strong> —— 阶段：" +
    doneNames.map((n) => '<span class="chip">' + n + " ✅</span>").join(" ");
}

function renderGenesList(genes) {
  const el = document.getElementById("genes-list");
  if (!genes || !genes.length) {
    el.classList.add("hidden");
    return;
  }
  el.classList.remove("hidden");
  el.innerHTML =
    '<span class="genes-label">已跑基因：</span>' +
    genes
      .map((g) => {
        const active = g === currentGene ? " gene-chip-active" : "";
        return '<span class="gene-chip' + active + '" data-gene="' + g + '">' + g + "</span>";
      })
      .join("");
}

function bindGeneChips() {
  document.querySelectorAll(".gene-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const g = chip.getAttribute("data-gene");
      if (g && g !== currentGene) {
        choose(g);
      }
    });
  });
}

function renderStatus(data, runs) {
  const options = runs.map(run => {
    const time = run.created_at ? new Date(run.created_at).toLocaleString() : run.execution_id;
    return new Option(time + " · " + label(run.status) + " · " + run.execution_id.slice(-8), run.execution_id);
  });
  const picker = byId("runs");
  if (picker.dataset.version !== JSON.stringify(runs.map(r => [r.execution_id,r.status]))) {
    picker.replaceChildren(...options);
    picker.dataset.version = JSON.stringify(runs.map(r => [r.execution_id,r.status]));
  }
  picker.value = execution || "";
  const run = data.execution;
  const elapsed = run?.elapsed_seconds;
  byId("run-info").textContent = run ? [label(run.status), elapsed != null ? elapsed.toFixed(1)+" 秒" : "",run.error].filter(Boolean).join(" · ") : "暂无记录";
  byId("clear-run").disabled = !execution || execution === "legacy" || data.job.running;
  byId("config-btn").disabled = !execution || execution === "legacy";
  byId("logs-btn").disabled = !execution;
  byId("run-btn").disabled = data.job.running;
  if (!byId("log-stage").length) {
    byId("log-stage").replaceChildren(...data.stages.filter(s=>s.status!=="not_implemented").map(s=>new Option(s.name,s.id)));
  }
  renderStages(data.stages);
  renderSummary(data.summary, data.stages);
  renderGenesList(data.genes);
  bindGeneChips();
  const hint = document.getElementById("job-hint");
  if (data.job.running) {
    hint.textContent = "运行中（基因：" + data.job.gene + "）";
  } else if (currentGene) {
    hint.textContent = "当前查看基因：" + currentGene;
  } else {
    hint.textContent = "";
  }
  return data.job.running;
}

function renderResults(data) {
  const r = data.report;
  byId("report-stats").textContent = r ? "综合评分 " + (r.score?.toFixed(3) ?? "未知") +
    " · 置信度 " + (r.confidence?.toFixed(3) ?? "未知") +
    " · 缺失证据 " + (r.missing.join("、") || "无") : "";
  renderReport(data.report);
  renderVariant(data.variant_input);
  renderScores(data.scores);
  renderRanked(data.ranked);
  renderHotspots(data.ranked);
  renderAssessment(data.assessment_scores);
  renderGeneError(data.variant_error);
  renderErrors(data.variant_error, data.structure_error, data.target_error, data.assessment_error);
}

function renderGeneError(verr) {
  const el = document.getElementById("gene-error");
  if (verr && (verr.error_message || "").indexOf("未找到") >= 0) {
    el.textContent = "⚠️ " + verr.error_message;
    el.classList.remove("hidden");
  } else {
    el.classList.add("hidden");
  }
}

function renderVariant(vi) {
  const section = document.getElementById("variant-section");
  if (!vi) {
    section.classList.add("hidden");
    return;
  }
  section.classList.remove("hidden");
  document.getElementById("variant-meta").innerHTML =
    "<span>基因：" + (vi.gene_symbol || "") + "</span> · " +
    "<span>UniProt：" + (vi.uniprot_accession || "") + "</span> · " +
    "<span>蛋白：" + (vi.protein_name || "") + "</span> · " +
    "<span>长度：" + (vi.sequence_length || "") + "</span>";

  const rows = (vi.variants || [])
    .map(
      (v) =>
        "<tr><td>" + (v.position ?? "") + "</td>" +
        "<td>" + (v.wildtype ?? "") + "</td>" +
        "<td>" + (v.mutant ?? "") + "</td>" +
        "<td>" + (v.hgvs_protein ?? "") + "</td>" +
        "<td>" + (v.clinical_significance ?? "") + "</td>" +
        "<td>" + (v.disease ?? "") + "</td></tr>"
    )
    .join("");
  document.getElementById("variant-table").innerHTML =
    "<thead><tr><th>位置</th><th>野生</th><th>突变</th><th>HGVS</th><th>临床意义</th><th>疾病</th></tr></thead><tbody>" +
    rows +
    "</tbody>";
}

function renderScores(scores) {
  const section = document.getElementById("score-section");
  if (!scores) {
    section.classList.add("hidden");
    return;
  }
  section.classList.remove("hidden");
  document.getElementById("score-meta").innerHTML =
    "<span>结构：" + (scores.structure_id || "") + "</span> · " +
    "<span>来源：" + (scores.structure_source || "") + "</span> · " +
    "<span>引擎：" + (scores.engine || "") + "</span>";

  const rows = (scores.variant_scores || [])
    .map((s) => {
      const c = s.confidence || {};
      const flags = [];
      if (!c.covered) flags.push("未覆盖");
      if (c.wildtype_match === false) flags.push("野生型不匹配");
      if (c.in_disordered_region) flags.push("无序区");
      const ddg = s.ddg === null || s.ddg === undefined ? "—" : Number(s.ddg).toFixed(2);
      return (
        "<tr><td>" + s.position + "</td>" +
        "<td>" + (s.wildtype ?? "") + "</td>" +
        "<td>" + (s.mutant ?? "") + "</td>" +
        "<td>" + ddg + "</td>" +
        "<td>" + (flags.join(", ") || "—") + "</td></tr>"
      );
    })
    .join("");
  document.getElementById("score-table").innerHTML =
    "<thead><tr><th>位置</th><th>野生</th><th>突变</th><th>ΔΔG (kcal/mol)</th><th>标记</th></tr></thead><tbody>" +
    rows +
    "</tbody>";
}

const IMPACT_LABEL = {
  destabilizing: "去稳定",
  stabilizing: "过稳定",
  neutral: "中性",
  unscored: "无分数",
};

function renderRanked(ranked) {
  const section = document.getElementById("ranked-section");
  if (!ranked) {
    section.classList.add("hidden");
    return;
  }
  section.classList.remove("hidden");
  document.getElementById("ranked-meta").innerHTML =
    "<span>基因：" + (ranked.gene_symbol || "") + "</span> · " +
    "<span>阈值：" + (ranked.ddg_threshold || "") + " kcal/mol</span> · " +
    "<span>方向：" + (ranked.impact_direction || "") + "</span>";

  const rows = (ranked.ranked_variants || [])
    .map((r) => {
      const ddg = r.ddg === null || r.ddg === undefined ? "—" : Number(r.ddg).toFixed(2);
      return (
        "<tr><td>" + r.rank + "</td>" +
        "<td>" + r.position + "</td>" +
        "<td>" + (r.wildtype ?? "") + "</td>" +
        "<td>" + (r.mutant ?? "") + "</td>" +
        "<td>" + (r.hgvs_protein ?? "") + "</td>" +
        "<td>" + ddg + "</td>" +
        "<td>" + (IMPACT_LABEL[r.impact_class] || r.impact_class) + "</td></tr>"
      );
    })
    .join("");
  document.getElementById("ranked-table").innerHTML =
    "<thead><tr><th>名次</th><th>位置</th><th>野生</th><th>突变</th><th>HGVS</th><th>ΔΔG</th><th>分类</th></tr></thead><tbody>" +
    rows +
    "</tbody>";
}

function renderHotspots(ranked) {
  const section = document.getElementById("hotspot-section");
  if (!ranked || !ranked.hotspots || !ranked.hotspots.length) {
    section.classList.add("hidden");
    return;
  }
  section.classList.remove("hidden");
  document.getElementById("hotspot-meta").innerHTML =
    "<span>共 " + ranked.hotspots.length + " 个候选位点（≥2 个高破坏变异在 3D 上聚成一簇）</span>";

  const rows = ranked.hotspots
    .map((h) => {
      const flags = [];
      if (h.in_disordered_region) flags.push("无序区");
      return (
        "<tr><td>" + h.id + "</td>" +
        "<td>" + (h.positions || []).join(", ") + "</td>" +
        "<td>" + h.variant_count + "</td>" +
        "<td>" + Number(h.mean_ddg).toFixed(2) + "</td>" +
        "<td>" + Number(h.max_ddg).toFixed(2) + "</td>" +
        "<td>" + (flags.join(", ") || "—") + "</td></tr>"
      );
    })
    .join("");
  document.getElementById("hotspot-table").innerHTML =
    "<thead><tr><th>ID</th><th>位置</th><th>变异数</th><th>平均 ΔΔG</th><th>最大 ΔΔG</th><th>标记</th></tr></thead><tbody>" +
    rows +
    "</tbody>";
}

const ASSESS_VERDICT = {
  positive: "✔ 有利",
  negative: "✘ 不利",
  unknown: "? 无数据",
  insufficient_evidence: "证据不足",
};

function renderAssessment(as) {
  const section = document.getElementById("assessment-section");
  if (!as) {
    section.classList.add("hidden");
    return;
  }
  section.classList.remove("hidden");
  const rank = (as.ranking && as.ranking[0]) || {};
  document.getElementById("assessment-meta").innerHTML =
    "<span>基因：" + (as.gene_symbol || "") + "</span> · " +
    "<span>综合结论：" + (ASSESS_VERDICT[rank.verdict] || rank.verdict) + "</span> · " +
    "<span>证据覆盖：" + Math.round((rank.coverage || 0) * 100) + "%</span>";

  const rows = [];
  const gene = as.gene || {};
  Object.keys(gene).forEach(function (dim) {
    (gene[dim].assessors || []).forEach(function (a) {
      const sc = a.score === null || a.score === undefined ? "—" : Number(a.score).toFixed(2);
      const cf = a.confidence === null || a.confidence === undefined ? "—" : Number(a.confidence).toFixed(2);
      rows.push(
        "<tr><td>" + dim + "</td>" +
        "<td>" + a.assessor + "</td>" +
        "<td>" + (ASSESS_VERDICT[a.verdict] || a.verdict) + "</td>" +
        "<td>" + sc + "</td>" +
        "<td>" + cf + "</td></tr>"
      );
    });
  });
  document.getElementById("assessment-table").innerHTML =
    "<thead><tr><th>维度</th><th>评估角度</th><th>结论</th><th>分数</th><th>置信度</th></tr></thead><tbody>" +
    rows.join("") +
    "</tbody>";
}

const REPORT_ICON = {
  positive: "✅",
  negative: "❌",
  insufficient_evidence: "❓",
};

function renderReport(report) {
  const wrap = document.getElementById("report-wrap");
  if (!report) {
    wrap.classList.add("hidden");
    return;
  }
  wrap.classList.remove("hidden");

  const icon = REPORT_ICON[report.verdict] || "❓";
  document.getElementById("report-headline").innerHTML =
    '<span class="report-icon">' + icon + "</span>" +
    "<span><strong>" + report.gene + "</strong>：" + report.verdict_label + "</span>";

  const dims = (report.dimensions || []).map(function (d) {
    const dicon = REPORT_ICON[d.verdict] || "❓";
    const evs = (d.evidences || []).map(function (e) {
      return "<li>" + e + "</li>";
    }).join("");
    return (
      '<div class="report-dim">' +
      '<div class="report-dim-head">' + dicon + " <strong>" + d.name + "</strong>：" + d.conclusion + "</div>" +
      '<ul class="report-evidences">' + evs + "</ul>" +
      "</div>"
    );
  }).join("");
  document.getElementById("report-dimensions").innerHTML = dims;

  const dir = report.direction;
  if (dir) {
    document.getElementById("report-direction").innerHTML =
      '<div class="direction-box">' +
      '<div class="direction-head">🧭 成药方向：<strong>' + dir.label + "</strong></div>" +
      '<div class="direction-detail">' + dir.detail + "</div>" +
      "</div>";
  } else {
    document.getElementById("report-direction").innerHTML = "";
  }

  const pct = Math.round((report.coverage || 0) * 100);
  document.getElementById("report-coverage").innerHTML =
    '<div class="coverage-head">证据完整度：<strong>' + report.coverage_label + "</strong>（" + pct + "%）</div>" +
    '<div class="coverage-bar"><div class="coverage-fill" style="width:' + pct + '%"></div></div>';

  const caveatEl = document.getElementById("report-caveats");
  if (report.caveats && report.caveats.length) {
    caveatEl.innerHTML =
      '<div class="caveat-head">⚠️ 需要注意</div>' +
      "<ul>" + report.caveats.map(function (c) { return "<li>" + c + "</li>"; }).join("") + "</ul>";
    caveatEl.classList.remove("hidden");
  } else {
    caveatEl.classList.add("hidden");
  }
}

function renderErrors(verr, serr, terr, aerr) {
  const section = document.getElementById("error-section");
  const msgs = [];
  if (verr) msgs.push("[变异拉取] " + verr.error_message);
  if (serr) msgs.push("[结构建模] " + serr.error_message);
  if (terr) msgs.push("[靶点验证] " + terr.error_message);
  if (aerr) msgs.push("[靶点复筛] " + aerr.error_message);
  if (!msgs.length) {
    section.classList.add("hidden");
    return;
  }
  section.classList.remove("hidden");
  document.getElementById("error-text").textContent = msgs.join("\n");
}

document.getElementById("run-btn").addEventListener("click", async () => {
  const gene = document.getElementById("gene").value.trim();
  if (!gene) {
    alert("请输入基因名");
    return;
  }
  const resp = await fetch("/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ gene: gene }),
  });
  if (resp.status === 409) {
    alert("已有任务在运行，请稍候");
    return;
  }
  if (!resp.ok) {
    alert(JSON.stringify((await resp.json()).detail));
    return;
  }
  choose(gene, (await resp.json()).execution_id);
  document.getElementById("gene-error").classList.add("hidden");
});

document.getElementById("clear-gene-btn").addEventListener("click", async () => {
  if (!currentGene) {
    alert("没有当前基因可清");
    return;
  }
  if (!confirm("确定清空基因 " + currentGene + " 的所有产物吗？")) {
    return;
  }
  const resp = await fetch("/api/clear?scope=gene&gene=" + encodeURIComponent(currentGene), { method: "POST" });
  if (resp.status === 409) {
    alert("任务运行中，无法清空");
    return;
  }
  if (!resp.ok) {
    alert("清空失败");
    return;
  }
  choose(null);
});

document.getElementById("clear-btn").addEventListener("click", async () => {
  if (!confirm("确定清空 outputs/ 下所有基因的产物吗？")) {
    return;
  }
  const resp = await fetch("/api/clear?scope=all", { method: "POST" });
  if (resp.status === 409) {
    alert("任务运行中，无法清空");
    return;
  }
  if (!resp.ok) {
    alert("清空失败");
    return;
  }
  choose(null);
});

byId("runs").onchange = event => choose(currentGene, event.target.value);
byId("clear-run").onclick = async () => {
  if (!confirm("确认删除 " + currentGene + " 的实验 " + execution + " 及其所有文件？")) return;
  const resp = await fetch("/api/clear?scope=run&" + query(), {method:"POST"});
  if (resp.ok) choose(currentGene);
  else alert((await resp.json()).detail);
};

async function detail(log) {
  const key = query();
  const box = byId("run-detail");
  if (!box.hidden && box.dataset.key === key + log + byId("log-stage").value) {
    box.hidden = true;
    return;
  }
  const stage = byId("log-stage").value;
  try {
    const value = await get((log ? "/api/logs/" + stage : "/api/config") + "?" + key);
    if (key !== query() || stage !== byId("log-stage").value) return;
    box.dataset.key = key + log + stage;
    box.textContent = log ? value.lines.join("\n") || "暂无日志" : JSON.stringify(value,null,2);
    box.hidden = false;
  } catch (e) { alert(e.message); }
}
byId("config-btn").onclick = () => detail(false);
byId("logs-btn").onclick = () => detail(true);
byId("log-stage").onchange = () => { byId("run-detail").hidden = true; };
get("/api/environment").then(env => {
  byId("environment").textContent = [...env.errors,...env.warnings].join("\n") || "环境检查通过";
}).catch(e => { byId("environment").textContent = e.message; });

async function tick() {
  const version = ++revision;
  try {
    const data = await get("/api/status?" + query());
    if (version !== revision) return;
    currentGene = data.current_gene;
    execution = data.execution?.execution_id || null;
    const [runs, results] = currentGene ? await Promise.all([
      get("/api/runs?gene=" + encodeURIComponent(currentGene)),
      execution ? get("/api/results?" + query()) : {}
    ]) : [[],{}];
    if (version !== revision) return;
    renderStatus(data, runs);
    renderResults(results);
  } catch (e) {
    if (version === revision) byId("run-info").textContent = e.message;
  } finally {
    if (version === revision) setTimeout(() => {
      if (version === revision) tick();
    }, 1500);
  }
}
tick();
