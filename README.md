# Cross-Species Single-Cell Integration: Tool Selection Advisor

A predictive decision-support system for choosing an integration tool for
cross-species single-cell data, together with an autonomous decision agent
that plans, calls tools, and self-corrects.

跨物种单细胞整合的工具选型系统。给定物种对、器官、细胞数与同源基因对数，
预测 7 种常用整合工具的注释质量得分（y_bal），并给出预算内推荐与完整推理链。

---

## 1. What is in this archive

| Path | Contents |
|---|---|
| `app.py` | Root entry point (for Streamlit Cloud / Hugging Face Spaces) |
| `webapp/app_v4.py` | Main multi-page application |
| `agent/` | Agent: tool registry, planner, reflection loop, NL parser |
| `scripts/` | Benchmark engine, database layer, advisor, knowledge base |
| `dlfkit/` | Core prediction modules (feasibility, cost, model) |
| `model/` | Pretrained Ridge model + feature table + cost model + mapping counts |
| `data/dlf.db` | SQLite snapshot: 77 measurements × 11 tasks × 7 tools |
| `paths.py` | Path resolution (no absolute paths anywhere) |

**This archive contains processed intermediate results only** (metric matrices,
embeddings-derived features, mapping counts). No third-party raw sequencing
data is redistributed. See §6 for how to obtain the original datasets.

本归档只包含处理后的中间结果（指标矩阵、特征表、同源基因计数），
不包含他人原始测序数据。原始数据获取方式见第 6 节。

---

## 2. Environment

```
Python >= 3.10
pip install -r requirements-lock.txt   # exact versions used in the paper
# or, for a lenient install:
pip install -r requirements.txt
```

Measured with: Python 3.12, streamlit 1.67.0, pandas 3.0.6, numpy 2.5.4,
scikit-learn 1.9.1, joblib 1.6.0.

---

## 3. Quick start

```bash
# 1) unpack
tar xzf cross-species-advisor.tar.gz && cd cross-species-advisor

# 2) install
pip install -r requirements-lock.txt

# 3) run
streamlit run app.py
```

Open http://localhost:8501. The home page has a one-line input box at the top:
type a request in natural language and the agent will run.

```
人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟
```

Expected: the agent takes 3 steps (feasibility → scoring → measured-data check)
and recommends **scVI** with predicted y_bal ≈ 0.65 and ≈ 21 min wall time.

---

## 4. Reproduce the benchmark table

```bash
python3 - <<'EOF'
import sys; sys.path[:0] = ['scripts', 'dlfkit']
import benchmark as BM
r = BM.score_pair(mya=563.0, n_map=7000, cells=90000, budget=30)
print(r['rows'].to_string(index=False))
print('recommend:', r['recommend'])
print('95% half-width:', round(r['q95'], 4))
EOF
```

Expected output characteristics:

- 7 tools scored; scANVI excluded by rule when no target labels are supplied
- recommendation `scVI`, predicted y_bal ≈ 0.652
- 95% interval half-width `q95 ≈ 0.2463`

To regenerate the full 11-task × 7-tool matrix and the predicted-vs-measured
table (77 rows):

```bash
python3 scripts/build_benchmark_pack_v2.py
```

Expected aggregate: **MAE ≈ 0.072, median bias ≈ 0.000**.

---

## 5. Reproduce the agent's decisions

```bash
python3 - <<'EOF'
import sys; sys.path[:0] = ['agent', 'scripts', 'dlfkit']
import intent, tools_dlf
from planner import Planner
from core import Loop

params, notes = intent.parse('同物种跨器官，心脏到鳃，怎么跑')
state = Loop(tools_dlf.build_registry(), Planner(), max_steps=12).run(
    goal='demo', params={**params, 'question': 'demo'})
for s in state.as_dict()['steps']:
    print(s['step'], s['tool'], '|', s['why'])
print(state.as_dict()['conclusion']['answer'][:300])
EOF
```

Four reference behaviours described in the paper:

| Scenario | Behaviour |
|---|---|
| Same species, same organ | 1 step, no ranking — integration is unnecessary |
| Same species, cross organ | scores but refuses to recommend; warns about label-transfer inflation |
| Cross species, sufficient mapping | scores, recommends, checks measured data |
| Insufficient mapping (<2000 pairs) | refuses to score; gives a route to fix annotations |

An additional self-correction path: when no tool fits the budget, the agent
relaxes the budget by 1.5× and retries (at most twice), and records this in
the trace.

---

## 6. Data availability

Original public datasets used to derive the measurements are **not**
redistributed here. They should be obtained from their primary sources:

| Source | Where |
|---|---|
| Tabula Sapiens / tissue atlases | CELLxGENE Census, GEO, or the original publications |
| Cross-species orthology | OrthoFinder or bidirectional BLAST + RBH (see Methods) |
| Lamprey / zebrafish / mouse heart atlases | listed in the paper's supplementary table |

Processing pipeline: QC → normalisation → HVG (Method A) → 30-dim embedding →
7 integration tools → 11 evaluation metrics → annotation quality (y_bal).

To rebuild the measurement table from your own runs, place a CSV with the
required 13 columns into the app's **数据管理 (Data management)** page; it will
validate and import.

---

## 7. Model card

| Item | Value |
|---|---|
| Model | Ridge regression, 11 metric features + meta features |
| Training set | 77 measurements / 11 tasks / 7 tools |
| Internal validation | leave-one-task-out, R² ≈ 0.713 |
| External validation | T12 independent set, Spearman ρ ≈ 0.304 |
| Prediction interval | 95% half-width ≈ 0.246 (constant, from residual distribution) |

### Known limitations (please read before citing numbers)

1. **Only 4 of 7 tool columns carry real signal.** For scANVI, SAMap and SATURN
   the per-tool R² is 0.00 / 0.09 / 0.05 — their predictions collapse toward the
   training mean. The identical 0.4926 interval width on those rows is the
   evidence: it is exactly 2 × q95. Treat these three as "unavailable", not as
   ranked candidates.
2. **Intervals are wide (±0.25).** This follows from 77 samples, not from a bug.
   The system reports ranking and intervals, never a point prediction as truth.
3. **No absolute-accuracy claim.** On a genuinely new species pair the point
   estimate must not be extrapolated; only the ordering is meaningful.
4. **The agent is deterministic.** It contains no LLM. Planning is rule-driven
   and therefore reproducible, auditable and hallucination-free. Every step's
   rationale is logged and exportable as JSON/CSV.

---

## 8. Citation

```bibtex
@software{cross_species_advisor_2026,
  title  = {Cross-Species Single-Cell Integration: Tool Selection Advisor},
  author = {<AUTHORS>},
  year   = {2026},
  doi    = {<ZENODO DOI>},
  note   = {Version <v1.0>}
}
```

Development version: `<GITHUB URL>`

---

## 9. License

MIT — see `LICENSE`.
