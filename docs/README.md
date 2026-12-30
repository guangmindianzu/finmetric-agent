# FinMetric Agent · 金融计量实证 Harness

一个**独立**的金融计量研究 Agent（不依赖 Trae / WorkBuddy / Codex 运行时）：自己实现模型适配、规划与拆解、工具契约、验证、分层记忆、可观测性与全链路落盘。以老师的 Mini Harness（约 150 行、2 个文件）为起点，补齐其课件总结的「让 Agent 可靠的六件事」，面向「常见测评问题」覆盖的金融计量实证任务：

- 描述性统计与分组对比、数据体检
- 多表合并与键唯一性 / 匹配率 / 样本膨胀诊断
- 指标构造（四则运算、条件筛选、滞后项、缩尾）
- OLS、面板混合 OLS / 固定效应 FE / 随机效应 RE + 模型检验（F、Breusch-Pagan LM、Hausman）
- 双重差分 DID（2×2 与 TWFE）、动态效应 / 事件研究、事前平行趋势联合检验
- 工具变量 IV-2SLS（第一阶段偏 F、弱工具诊断、DWH 内生性检验、Sargan 过度识别检验）
- 倾向得分匹配 PSM（Logit、卡尺近邻、共同支撑、匹配前后平衡性 SMD、ATT）
- 应计盈余管理（Jones / 修正 Jones 模型、可操控应计 DA）
- 任意定制计算（`run_python`，带超时、源码与输出留存）

> 当前阶段：**第一阶段**（Agent 主体 + 评分器 + 演示数据与自测）与 **第二阶段**（官方真实数据下载与派生、50 道高难题库、逐题 8 步 100 分评分细则、更多领域工具、出题逻辑说明）均已完成；剩余 50 题、批量实跑与对照实验在后续补齐。详见文末「第二阶段」与 [出题逻辑与评分标准说明.md](eval/出题逻辑与评分标准说明.md)。

---

## 1. 快速开始

### 1.1 环境

Python 3.10+（已在 Python 3.13 验证）。依赖见 `requirements.txt`：`pandas numpy scipy statsmodels linearmodels openpyxl`。

```powershell
# 在 finmetric-agent 目录下
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

> 本工作区已在上一级目录建好 `.venv`，可直接使用 `..\.venv\Scripts\python.exe`；`start.bat` 会自动寻找 `.venv` 或 `..\.venv`。

### 1.2 配置模型（DeepSeek）

编辑 `config.json` 的 `api_key`，或设置环境变量 `DEEPSEEK_API_KEY`，或在启动后点右上角 ⚙ 在页面里填写（保存到本机 `config.json`，页面只显示脱敏提示）。

```json
{
  "provider": "deepseek",
  "model": "deepseek-chat",
  "api_base": "https://api.deepseek.com",
  "api_key": "",
  "api_key_env": "DEEPSEEK_API_KEY",
  "temperature": 0.1,
  "max_tokens": 4096,
  "max_steps": 14,
  "max_repair_rounds": 2
}
```

- **不要**把真实 Key 提交到仓库；仓库里的 `config.json` 默认留空。
- 也可切换 `provider` 为 `openai`（任意 OpenAI 兼容接口）、`ollama`（本地模型）。
- **离线 Mock 模式**（`provider: "mock"`，无需 Key）：内置 7 类演示题的固定脚本，用于在无网络/无 Key 时验证 UI、链路、验证层与评分器；它不是真实模型能力。

### 1.3 启动

```powershell
.\start.bat
# 或
..\.venv\Scripts\python.exe run.py --port 8765
```

浏览器打开 `http://127.0.0.1:8765/`。服务只监听 `127.0.0.1`。

页面操作：左侧选择运行历史（可回放任意一次运行）；中间提问；右侧「链路时间线 / 记忆 / 校验」三个面板实时展示规划、模型调用、工具执行、验证与修复。顶部可切换工作目录（数据文件夹）。

### 1.4 运行测试

```powershell
cd finmetric-agent
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

共 23 个测试，覆盖：工具数值与独立参考实现对照（描述统计 vs numpy、FE vs LSDV、OLS vs statsmodels、DID 解析值、IV 生成系数、PSM 平衡性等）、验证层规则、修复回合、评分器正反例、Mock 端到端链路。当前全部通过。

---

## 2. 目录结构

```
finmetric-agent/
├─ run.py                    启动入口
├─ start.bat                 Windows 一键启动
├─ config.json               本地配置（api_key 留空）
├─ agent/
│  ├─ config.py              配置读写、Key 脱敏、环境变量
│  ├─ llm.py                 模型适配（DeepSeek/OpenAI 兼容/Ollama/Mock）+ JSON 解析 + 重试 + 成本估算
│  ├─ prompts.py             系统提示、输出协议、工具契约、知识卡按需预加载
│  ├─ memory.py              分层记忆（RunMemory）
│  ├─ trace.py               可观测性（JSONL 事件流 + run.json）
│  ├─ verifier.py            验证层（数值落地、计划闭合、假设、警告回应）
│  ├─ orchestrator.py        核心循环：规划→工具→记忆→验证→修复→落盘
│  ├─ tools/
│  │  ├─ __init__.py         工具注册表、参数校验、统一返回与错误分类
│  │  ├─ data_tools.py       list_files / inspect_data / describe / correlation / merge_data / build_indicator
│  │  ├─ econometrics.py     ols_regression / panel_model / did_estimate / iv_2sls / psm_match
│  │  ├─ earnings_management.py  estimate_discretionary_accruals
│  │  ├─ python_tool.py      run_python（子进程、超时、源码与输出留存）
│  │  └─ knowledge_tool.py   load_knowledge
│  └─ knowledge/             7 张领域知识卡（DID、面板、IV、PSM、盈余管理、合成控制、数据与合并）
├─ server/
│  ├─ app.py                 标准库 HTTP 服务（仅本机）
│  └─ static/index.html      单页前端（无外部 CDN）
├─ workspace/                默认工作目录（演示数据）
│  ├─ sample_data/sales.csv  老师示例包中的销售数据
│  └─ demo/                  自造演示数据（did_demo / firm_panel / city_panel / psm_demo / iv_demo / merge_* / earnings_demo）
├─ scripts/make_demo_data.py 演示数据生成脚本（固定随机种子，可复现）
├─ runs/<run_id>/            每次运行的完整记录（见第 5 节）
├─ eval/
│  ├─ grader.py              评分器（按 rubric 逐项给分并记录证据）
│  ├─ runner.py              批量评测入口（后续 100 题直接使用）
│  ├─ demo_questions.jsonl   7 道演示题
│  └─ rubrics/demo_did.json  DID 演示题评分细则示例
└─ tests/test_finmetric.py   自测
```

---

## 3. 六件事如何落地（对照老师的 Mini Harness 课件）

| 维度 | Mini Harness | FinMetric Agent |
|---|---|---|
| 计划与拆解 | 没有，直接写代码 | 首轮强制输出 `plan`（步骤/工具/状态）；`memory.plan` 跨步骤追踪；`finish.plan_status` 闭合计划；验证层检查未完成步骤 |
| 工具契约 | 只有「执行 Python」 | 14 个注册工具，每个有显式参数 schema（类型/必填/默认值/枚举）；参数校验错误返回可用签名；统一返回 `{ok,data,summary,warnings,artifacts}` 或 `{ok:false,error:{type,message,hint,details}}` |
| 验证 | 跑通即结束 | 提交前自检：关键结果数值落地（必须出现在工具结果中并标注 step）、答案数字溯源、工具使用检查、计划闭合、因果题识别假设、局限说明、是否回应工具警告；`fail` 触发修复回合（默认最多 2 轮） |
| 记忆 | 最近 20 条消息 | 分层：工作消息窗口（10 条）+ 任务状态（计划/事实/假设/局限/数据字典/中间产物/工具日志/知识卡）持久化为 `memory.json`；领域知识卡按问题关键词自动预加载 + 按需 `load_knowledge` |
| 可观测性 | 只打印输出 | `trace.jsonl` 全事件流（llm / plan / tool_call / tool_result / verification / repair / final / error）、`run.json`（状态、耗时、token、成本估算、错误）、每步工具返回单独落盘、`steps/step_XX*.json`、`code/` 源码与输出、`answer.md`、`result.json`；前端可实时查看并回放历史 |
| 模型 | 本地 8B / 通用在线 | 适配层统一 `chat(messages,cfg)`：DeepSeek（默认，JSON 模式）、任意 OpenAI 兼容接口、Ollama、离线 Mock；失败自动重试；按配置估算成本；模型可随时替换 |

---

## 4. 一次运行的完整链条

```
用户问题
  │
  ▼
[规划] LLM 首轮输出 plan + 第一个 action（工具调用或 finish）
  │
  ▼
[工具契约校验] 参数类型/必填/枚举/未知参数 → 不合法直接返回 invalid_args + 正确签名
  │
  ▼
[执行] 领域工具或 run_python（记录耗时、输出、警告、产物）
  │
  ▼
[记忆更新] 数据字典/计划/工具日志/警告写入 memory.json；观测结果 JSON 回传模型
  │                           （附当前记忆快照，保证长任务不丢状态）
  ▼
[循环] 模型继续调用工具 / 更新计划 / 调用 finish（上限 max_steps）
  │
  ▼
[验证层] C1 答案非空 → C2 关键结果落地 → C3 答案数字溯源 → C4 工具记录
          → C5 计划闭合 → C6 识别假设 → C7 局限 → C8 工具警告回应
  │
  ├─ fail 且还有修复次数 → 把验证反馈交回模型（repair 事件），回到循环
  │
  ▼
[落盘] trace.jsonl / run.json / memory.json / answer.md / result.json / steps/
  │
  ▼
[评分器] 读取产物 + rubric → 逐项得分 + 证据来源 + 链条摘要 → grade.json
```

**关键设计取舍**

- 用 **JSON 动作协议**而不是依赖各厂商的 function calling：DeepSeek / OpenAI 兼容 / Ollama / Mock 一套协议，便于回放、评分与审计；解析器支持代码围栏、前后文字、尾逗号修复。
- **数值落地**是验证核心：模型提交的 `key_results` 中每个数字必须能在某个成功工具结果（按标注的 step）中找到；回答文本中的数字做提示性核对（容忍合理四舍五入；过滤 P25/P75、R²、年份等标签数字）。
- 工具返回的警告（fan-out、弱工具、事前趋势拒绝、SMD>0.1、聚类数过少等）会写入记忆的「未决问题」，验证层检查最终回答是否提及相关限制。
- 领域工具做**反幻觉式设计**：比如 `merge_data` 用 `validate` 显式检查键唯一性，发现 m:1 被违反直接失败并返回诊断；`did_estimate` 只有 2 期时明确提示无法检验事前趋势；事件研究中从未处理组（`event_time` 为空）被保留为对照而不是被 dropna 丢掉；无从未处理组时自动提示饱和虚拟变量的共线问题。

---

## 5. 落盘记录（记忆链条）

每次运行在 `runs/<run_id>/` 下保存：

| 文件 | 内容 |
|---|---|
| `run.json` | run_id、问题、工作目录、provider/model、状态、起止时间、耗时、累计 token、成本估算、验证摘要 |
| `trace.jsonl` | 追加式事件流，每条含 seq、ts、type、title、status、duration_ms、tokens、data（llm 的 thought/action/usage；工具调用的 args；工具返回的完整结果；验证的逐项 checks；修复反馈；最终答案） |
| `memory.json` | 计划及状态、关键结果（含 source step）、假设、局限、已见数据的数据字典、中间产物、工具日志、工具警告、知识卡、历次验证报告 |
| `answer.md` | 人类可读的复盘文档：问题、回答、关键结果表、假设、局限、自检报告、链路概要 |
| `result.json` | 完整 API 返回对象（前端回放与评分器共用） |
| `steps/step_XX_<tool>.json` | 每一步的工具入参、返回、耗时 |
| `code/step_XX.py`、`code/step_XX.out.txt` | `run_python` 实际执行的源码与完整 stdout/stderr |
| `grade.json` | 评分器按 rubric 生成的逐项得分与证据（打分后产生） |

样例（DID 演示题）的链路事件：`run_start → plan → llm(inspect_data) → tool_call → tool_result → llm(did_estimate) → tool_call → tool_result → llm(finish) → verification → final`。

---

## 6. 工具契约清单

所有工具统一返回：`{ok:true, data, summary, warnings, artifacts}` 或 `{ok:false, error:{type,message,hint,details?}}`。错误类型：`invalid_args`、`unknown_tool`、`file_not_found`、`data_error`、`computation_error`、`merge_validation_failed`、`python_execution_error`。

| 工具 | 作用 | 关键返回 |
|---|---|---|
| `list_files()` | 列出工作目录数据文件 | 文件列表 |
| `inspect_data(path, nrows?, sheet?)` | 数据体检、记录数据字典 | shape、每列类型/缺失/唯一值/样例、重复行数 |
| `describe(path, columns?, by?, sheet?)` | 描述统计（可分组） | 每条记录 `n, missing, mean, sd(ddof=1), min, p25, median, p75, max, skew`；分组均值与组样本量 |
| `correlation(path, columns?, method?)` | 相关矩阵与最强相关对 | 矩阵、top pairs |
| `merge_data(left, right, on, how?, validate?, suffixes?, output?, save?)` | 合并 + 键诊断 | 左右行数、唯一键、重复键、匹配率、fan-out、合并行数、输出路径 |
| `build_indicator(path, output, indicators, filters?, winsorize?, lags?, save?)` | 构造指标、滞后、缩尾 | 新列统计、剪裁数量、输出路径 |
| `ols_regression(path, y, x, cluster?, cov_type?, add_constant?)` | OLS + HC/聚类标准误 + VIF | 系数表（coef/se/t/p/CI/stars）、R²、F、VIF |
| `panel_model(path, y, x, entity, time, model=fe/re/pooled, entity_effects?, time_effects?, cluster?, tests?)` | 面板回归 + 模型选择检验 | 系数表、组内/整体 R²、F（混合 vs FE）、BP-LM（混合 vs RE）、Hausman（FE vs RE）、选择建议 |
| `did_estimate(path, y, entity, time, treat, post?, x?, cluster?, event_time?, dynamic?, baseline?)` | 二值 DID / TWFE；动态事件研究 | 二值：DID 估计、SE、四格均值、样本与实体数；动态：各相对期系数、事前趋势联合 Wald 检验、平均事后效应 |
| `iv_2sls(path, y, endog, instruments, exog?, cluster?, cov_type?)` | 2SLS | 二阶段系数表、第一阶段工具系数与偏 F / 稳健 Wald F、DWH 内生性检验、Sargan 过度识别 |
| `psm_match(path, treat, covariates, outcome?, caliper?, k?, replace?)` | 倾向得分匹配 | PS 模型、共同支撑、匹配数、平衡性（SMD before/after）、ATT 及检验 |
| `estimate_discretionary_accruals(path, firm, year, industry?, assets, net_income, cfo, revenue, receivables, ppe, variant?, use_lagged_assets?, min_obs?, output?, save?)` | 修正 Jones / Jones 模型 | DA 分布、分年度统计、分组回归系数、输出路径 |
| `run_python(code, label?, timeout?)` | 任意定制计算 | 退出码、输出、耗时、源码/输出路径、新产物；`ARTIFACT_DIR` 可写 |
| `load_knowledge(topic)` | 读取领域知识卡 | 知识卡正文 |
| `read_text(path, query?, max_chars?, start?)` | 读取文本/论文证据卡，可按关键词检索 | 命中行/文本片段 |
| `factor_regression(path, date, ret, factors, factor_data?, where?, start?, end?, cov_type?, nw_lags?)` | CAPM/FF3/FF5/Carhart 因子回归（HAC） | alpha（含年化）、因子载荷、t/p、R²、AIC/BIC |
| `fama_macbeth(path, date, y, x, nw_lags?)` | Fama-MacBeth 横截面回归 | 平均斜率、NW 标准误、t/p、平均 R² |
| `event_study(path, date, ret, event_dates?/event_col?, entity?, factors_data?, model?, est_window?, event_window?)` | 事件研究（market/FF3/constant_mean） | 平均 CAR、事件层面 t、朴素 t、beta、分事件/分实体结果 |
| `ts_diagnostics(path, date, columns, tests?)` | ADF/KPSS/Ljung-Box/ACF 诊断 | 各序列统计量、p、单整阶数 |
| `cointegration_test(path, date, y, x)` | Engle-Granger 协整 + ECM | EG 统计量/p、协整向量、γ、半衰期 |
| `var_granger(path, date, columns, maxlag?, ic?)` | VAR、稳定性、Granger 因果 | 选阶、伴随特征值、6 组 F/p |
| `garch_model(path, date, ret, p, q, dist?)` | GARCH(p,q)（arch） | ω/α/β/持续性/半衰期、年化无条件波动、残差诊断 |
| `rdd_estimate(path, y, running, cutoff, bandwidth?, order?, kernel?)` | Sharp RDD 局部多项式 | 跳跃估计、SE、带宽敏感性、安慰剂断点、密度检验 |
| `synthetic_control(path, unit, time, outcome, treated_unit, treat_time, donors?)` | 合成控制 | 权重、pre-fit、post gap、post/pre RMSPE 比、空间安慰剂 |
| `estimate_discretionary_accruals(..., filters?, winsorize?)` | Jones / 修正 Jones（新增 filters/winsorize） | 见上表 |

---

## 7. 演示数据与预期结果

`scripts/make_demo_data.py` 固定随机种子生成：

| 文件 | 用途 | 关键事实（测试断言） |
|---|---|---|
| `sample_data/sales.csv`（老师示例） | 描述统计 | revenue：n=36，均值 10099.54，sd 2893.04，中位数 9728.50，Q1 7774，Q3 12004.125，min 5394，max 17940 |
| `demo/did_demo.csv`（讲义样例） | 2×2 DID | 对照 9→10，处理 11→14，DID=2，N=8；仅两期数据，无法检验事前趋势 |
| `demo/firm_panel.csv` | 面板 FE/RE + 检验 | 60 家×6 年；政策对 ROA 真实效应 0.02；双向 FE（聚类公司）估计 ≈0.0231***；F 检验与 BP-LM 拒绝混合 OLS |
| `demo/city_panel.csv` | 多期 DID / 事件研究 | 40 城市×10 年，分批 2014/2016/2018 + 从未处理组；真实动态效应 0.4×(k+1)；事前趋势联合检验 p≈0.33（不拒绝） |
| `demo/psm_demo.csv` | PSM | 500 家；真实 ATT≈1.2；卡尺 0.05 无放回匹配 138 个处理组，匹配后 3 个协变量 |SMD|<0.1，ATT≈1.19 |
| `demo/iv_demo.csv` | IV-2SLS | 真实系数 1.5；OLS 因内生性有偏；2SLS≈1.50，第一阶段 F≈404，DWH 拒绝外生，Sargan p≈0.16（不拒绝过度识别约束） |
| `demo/merge_left.csv` / `merge_right.csv` / `merge_right_dup.csv` | 合并诊断 | `m:1` 左连接 60→60 行，左匹配率 58/60=96.67%；带重复键版本触发 `merge_validation_failed` 或 fan-out 警告（60+64→62 行） |
| `demo/earnings_demo.csv` | 修正 Jones 模型 | 36 家×6 年×3 行业；可用 180 个公司-年度、15 个行业-年度组；DA 均值≈0，|DA| 均值≈0.0115 |

---

## 8. 验证层与评分体系

### 8.1 Agent 自检（验证层）

- 输出 `verification = {status: pass|warn|fail, score: 0-100, checks: [...], evidence: {...}}`；`score = 100 - 30×fail - 5×warn`。
- **它不等于最终成绩**：它是交卷前自检，`fail` 会触发修复回合；`warn` 记录在案供复核。
- 评分端有独立评分规则与参考值（不由 Agent 自己说了算）。

### 8.2 评分器（`eval/grader.py`）

评分细则（rubric）与「改卷」对应：每个得分点 = 分值 + 判定条件 + 证据来源。示例见 `eval/rubrics/demo_did.json`：

| 得分点 | 分值 | 判定 | 评分器输出 |
|---|---|---|---|
| R1 DID 估计值 = 2 | 0.35 | 在关键结果/工具结果/答案中匹配数值（容差可配） | `找到 2.0 来自 key_results[0]` |
| R2 四格均值 9/10/11/14 | 0.20 | `numeric_set` 全部命中 | 来源标注到 `step2.did_estimate.data.cell_means.*` |
| R3 样本量 N=8 | 0.10 | `numeric` | `来自 key_results[2]` |
| R4 指出平行趋势假设 | 0.20 | `keyword_any` | 命中关键词 |
| R5 说明无法检验事前趋势 | 0.10 | `keyword_any` | 命中关键词 |
| P1 过程分：使用 `did_estimate` | 0.05 | `tool_used` | 列出成功工具序列 |

支持的判定类型：`numeric`、`numeric_set`、`keyword_any`、`keyword_all`、`tool_used`、`tool_ok`、`min_steps`、`has_key_results`、`verification`、`manual`。
数值证据有优先级：**key_results（0）> 工具计算/汇总结果（1）> 答案文本（2）**，并排除 `inspect_data` 的原始数据预览，避免「碰巧匹配到样本里的数字」；评分报告会给出每个得分点的匹配位置与 step，方便复查为什么不给分。

```powershell
# 给某次运行按 rubric 打分（默认写入 runs/<run_id>/grade.json）
..\.venv\Scripts\python.exe -m eval.grader --run runs\<run_id> --rubric eval\rubrics\demo_did.json

# 批量评测（后续 100 题直接复用；先可用 mock 试跑 7 道演示题）
..\.venv\Scripts\python.exe -m eval.runner --questions eval\demo_questions.jsonl --provider mock --out eval\results
```

---

## 9. 与老师 Mini Harness 的差异（可直接用于报告）

| 项 | Mini Harness | FinMetric Agent |
|---|---|---|
| 代码规模 | 2 文件 ~150 行 | 后端模块化（agent/ + tools/ + server/），前端单页 |
| 领域能力 | 通用 pandas 代码 | 14 个有契约的金融计量工具 + 7 张知识卡 + `run_python` 兜底 |
| 可靠性机制 | 无 | 计划、契约校验、验证层、修复回合、警告回传 |
| 记忆 | 最近 20 条消息 | 任务状态持久化 + 知识卡 + 数据字典 |
| 记录 | 临时脚本用完即删 | 每次运行完整落盘（事件流、每一步代码/输出/结果、记忆、答案、自检、评分） |
| 模型 | Ollama / 在线单函数 | 统一适配层，多后端、重试、JSON 修复、成本估算 |
| 评分 | 无 | rubric 评分器 + 批量 runner，输出可审计的逐项证据 |

---

## 10. 下一阶段（待与老师要求对齐后继续）

1. **题库（50 → 100 道）**：按讲义建议的五类组织（数据与指标 20、基础 DID 与推断 20、分批实施与动态效应 25、内生性与识别 20、论文表图与错误诊断 15），配「出题卡」：题号、知识点、难度、题面、输入数据、数据字典、目标输出、参考脚本、数值容差、给分点、场景标签；并设计成对识别题（如 A 题平行趋势 + B 题同期另一政策，暴露完全重合无法分离）。
2. **标准答案与评分细则**：每题独立参考脚本（不调用 Agent 工具，避免循环论证）产出参考数值；rubric 细分步骤分与标准结论关键词；判断题列可接受的不同解法。
3. **批量跑分与对照实验**：在冻结题库/配置/模型版本后，分别跑：A 参考解；B1 Trae/Web+A 模型、B2 另一 Harness+模型、B3 Codex+模型；C 本 Agent；输出总分、完全正确率、分题型得分、执行失败数、成本与 token 对比（对应老师加分项：同任务成本对比与原因分析）。
4. **论文实践案例**：按「研究问题→样本与变量→主结果→识别与稳健性→结论」重跑一个完整场景，逐步保存中间表与代码。
5. **工具补强**：异常收益（市场模型 AR/CAR，滚动窗口）、合成控制（SC 权重与安慰剂检验）等，视题目分布再决定是否纳入标准工具。

---

## 11. 说明与边界

- `run_python` 会在工作目录执行模型生成的任意 Python 代码（与 Mini Harness 相同），只在本机使用，不要暴露到公网；超时与源码/输出留存只解决工程与审计问题，不构成安全沙箱。
- 工具返回的统计检验结果（Hausman 负统计量、非平衡面板 BP-LM 近似、Sargan 同方差假设等）已在 warnings/notes 中标注适用条件；这些细节本身就是评分与报告要考察的内容。
- 所有演示数据均为模拟数据（随机种子固定），用于验证流程与预期数值，不代表真实经济关系。

---

## 12. 第二阶段新增：官方真实数据、50 题题库与 8 步评分标准

### 12.1 官方数据底座（`workspace/data/`）

下载脚本：`python scripts/download_official_data.py`（可 `--only kf,treasury,vix,fomc,sec,fdic,wb`）；
SEC 行业代码批量脚本：`python scripts/fetch_sec_sic_bulk.py`；FDIC 并行下载：`python scripts/download_fdic.py`；
派生数据与论文证据卡：`python scripts/build_derived_datasets.py`。所有来源、URL、行数、sha256 记录在 `workspace/data/PROVENANCE.json` 与 `DERIVED_PROVENANCE.json`。

| 文件 | 来源（官方/权威） | 说明 |
|---|---|---|
| `sec_fundamentals_raw/clean/industry.csv`、`sec_panel.csv`、`sec_peer_iv.csv` | 美国 SEC EDGAR XBRL Frames + DERA Financial Statement Data Sets（sub.txt SIC） | 2019–2023 上市公司面板；清洗样本 8,084 行/2,551 家；非金融面板 4,537 行/1,560 家（2020–2023）；同行工具变量面板 4,100 行 |
| `fdic_bank_panel.csv`、`fdic_bank_panel_annual.csv`、`fdic_durbin_panel.csv`、`fdic_2023_cross/h1/h2.csv`、`fdic_rdd_2009/2013.csv`、`fdic_psm*.csv` | FDIC BankFind API | 2005–2023 银行年度/半年度面板（255,883 行原始）；Durbin 处理组（2009 资产≥$10B）；$10B 断点横截面；PSM/PSM-DID 样本 |
| `ff_factors_daily/monthly.csv`、`ff49_industry_daily.csv`、`ff25_size_bm_monthly.csv`、`ff25_fm_panel.csv` | Kenneth R. French Data Library（达特茅斯学院） | F-F3/FF5/动量因子、49 行业日度、25 组合月收益与 Fama-MacBeth 面板 |
| `treasury_yields.csv`、`vix_daily.csv`、`fomc_dates.csv`、`macro_ts_monthly.csv`、`predictive_monthly.csv` | 美国财政部、CBOE、美联储理事会 | 日度国债收益率曲线（2000–）、VIX、2000–2025 FOMC 日期、月度宏观序列与预测回归面板 |
| `wb_macro_panel.csv`、`wb_country_meta.csv` | World Bank Open Data API | 217 个经济体 2000–2024 宏观面板与国别元数据 |
| `sim_staggered_did.csv`、`sim_weak_iv.csv`、`sim_concurrent_policy.csv` | 校准模拟（固定种子，明确标注） | 交错 DID 异质性效应、弱工具、同期完全重合政策陷阱 |
| `paper_cards/P001.md`、`P004.md`、`P009.md`、`P037.md` | 课程提供 50 篇顶刊论文提炼表（JF/JFE 2026） | 论文实证证据卡，供 Agent 用 `read_text` 查阅与诊断推理 |

### 12.2 50 道题与逐题评分细则

- 题库：`eval/questions_50.jsonl`（每题含题号、模块、难度、关联论文、测试能力、设计逻辑、数据文件、完整题面、参考答案、关键数字、rubric 路径）；构建脚本 `python -m eval.question_bank.build`。
- 逐题 100 分 rubric：`eval/rubrics/<ID>.json`（共 51 个文件，含旧演示 rubric）。
- 模块分布：A 描述统计与数据工程 6 题；B 合并、指标构造与会计应计 8 题；C 面板模型与模型检验 8 题；D DID、事件研究与动态效应 10 题；E IV / PSM / 合成控制 / RDD 8 题；F 资产定价、时间序列与论文诊断 10 题。难度：中等 23 题、难 27 题；直接关联 35 篇论文（P001–P050 中的实证方法/陷阱）。
- 出题逻辑、每题设计意图与评分说明见 `eval/出题逻辑与评分标准说明.md`。

### 12.3 评分标准 v2（8 步 × 100 分，细分到 25–35 个得分点）

默认权重：S1 问题理解与计量识别 12；S2 数据与样本构造 14；S3 代码实现与工具调用 12；S4 诊断与前提检验 14；S5 核心估计结果与数值准确性 22；S6 稳健性与深度 8；S7 金融经济解释与边界 10；S8 全链路轨迹与合规 8（概念型论文诊断题 F09/F10 权重改为 18/8/6/16/6/12/22/12）。

在原「6+1 维框架」上的增强：

1. **得分点细化**：每步再拆 2–4 个可机判 check（numeric / numeric_set / keyword / regex / tool_field / tool_used / artifact / memory / chain 等），实现步骤分与部分分。
2. **数值证据限定**：S5 数值默认只认工具计算结果（`evidence_scope=computed`，含 `run_python` 输出数字与 `read_text` 证据卡数字），不认仅出现在最终答案里的数字或原始数据预览；并加入小数值容差上限规则，避免 p 值等小数字被宽松绝对容差误匹配。
3. **工具字段核对**：诊断项要求真实工具字段（如 `did_estimate.pre_trend_test.p`、`iv_2sls.first_stage`、`psm_match.balance`、`rdd_estimate.density_test`、`garch_model.lb_resid2_q10_p`、`panel_model.tests.*`）。
4. **上游污染原则**：S5 数值项默认 `depends_on` 于 S2 样本/筛选得分点；S2 未通过则 S5 不得分（S3 过程分保留）。
5. **全链路合规 S8**：计划闭合、自检通过、key_results 全部可溯源（no fabrication）、事件链 plan→tool_result→verification→final 完整、数据字典与关键事实写入记忆、工具步骤 ≥2 成功。
6. **对纯聊天 Agent 的区分度**：用同一道 D01 的 golden run（94–100 分）对比无工具/无链条的纯文本回答，仅得 17/100（S3/S4/S5/S8 及证据类得分点全部无法满足）；这是设计目标，也是评分可靠性的核心来源。

### 12.4 新增工具与测试

新增 10 个领域工具（见第 6 节续表）与 3 张知识卡（asset_pricing / time_series / rdd_sc）；`estimate_discretionary_accruals` 增加 `filters` 与 `winsorize`；`panel_model` 增加 `cluster_col`（按行业等任意列聚类）；`ols_regression` 增加 `HAC` 与 `nw_lags`；`event_study` 在单事件多实体时输出 `entity_results` 排序。工具与既有 23 项自测仍全部通过。
