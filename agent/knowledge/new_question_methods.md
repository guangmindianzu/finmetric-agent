# 新增题型方法提示（N01–N14 能力清单）

## N01 标准描述统计表
- 列：变量、Variable、N、均值、标准差(ddof=1)、最小值、P25、中位数、P75、最大值、偏度、峰度（4 位小数）。
- 写清样本口径：年份范围、公司数、观测数、是否缩尾、ddof=1、峰度是超额峰度(pandas.kurt)还是原始峰度。
- 右偏(均值≫中位数)要说明；直接调用 describe（已含 skew/kurtosis）或 run_python 计算。

## N02 双样本对照
- 按中位数切分：high = x > median，low = x <= median；两组都要报 n、均值、中位数、标准差。
- 均值差 + Welch t（equal_var=False）+ p + SMD（均值差/合并标准差）。
- 解读：均值≫中位数=>右偏、少数极端值主导；p>0.05 只能说没有证据拒绝两组均值相同，不能说「两组收益相同」；SMD 看经济意义大小。

## N03 地图可视化
- gdp_pc 右偏且跨数量级 → 取 log 上色；缺失置灰并单列「无数据」图例；分位数分级色标。
- 合规：使用标准世界地图底图，正确标注中国台湾/香港/澳门为中国领土；代码须可复现（geopandas/plotly）。

## N04 CSMAR 找变量
- 先确定系列/表/字段代码/频率，再说明口径陷阱（资本化 vs 费用化、流通 vs 总股本、实际控制人 vs 控股股东、直接法 vs 间接法、合并 vs 母公司、复权与停牌）。见 `csmar_variables.md`。

## N05 比率指标（Amihud，已补 CSMAR 月/日个股回报率、成交额、流通市值）
- 数据：`data/csmar/trd_mnth/TRD_Mnth.csv`（月个股回报率，1990-12~2026-11，965,204 行、6,044 家，Stkcd+Trdmnt 无重复；Mretwd 月回报率、Mnvaltrd 月成交额(元)、Msmvosd 流通市值(千元)、Msmvttl 总市值(千元)、Markettype）；年度交易面板 `data/csmar/trd_mnth_annual.csv`（ret=年内 Mretwd 复利、valtrd=年内成交额和、mv/mvttl=年末市值、illiq、ret_next、nmonth_next）；日频年度稳健性 `data/csmar/trd_dalyr_annual_2009_2013.csv`（2009–2013，2,569,849 条日记录聚合）。
- 年度 ILLIQ = |ret_it| / valtrd_it × 1e8（valtrd 元）；样本=剔除 B 股(Markettype 2/8)、2006–2025、年内收益无缺失(nret==nmonth)、valtrd>0 → n=60,596、5,635 家；原始均值 0.0400、中位数 0.0012、sd 6.5803、P99 0.0457、max 1587.4110（000736 2007 年，仅交易 1 个月、valtrd=17,420 元）、偏度 233.0；年度 1%/99% 缩尾后均值 0.0035、sd 0.0090、P99 0.0411、max 0.1925、偏度 9.9。
- 合并诊断：`china_annual_panel.csv` 58,797 行、重复键 0；与年度 Amihud 样本匹配 50,687 行、匹配率 86.21%、未匹配 8,110 行（停牌/年内交易不足 12 个月、B 股/退市等）。
- 日频对比（2009–2013）：日频中位数 0.0551 vs 月频同年度 0.0023（水平不同），水平 Pearson 0.8697、Spearman 0.5335、对数 Pearson 0.4983。
- 直接调用 `amihud_illiq`（可传 merge_with、daily_path），或 run_python 按同一口径计算；先报 n/分布/极端值，再报缩尾与合并匹配率。

## N06 个股滚动异常量
- 估计窗 [τ−L, τ−1]（不含事件日/事件窗），滚动回归正常成交量，AV=实际−预测；常用 L=120 或 250 交易日。
- 更长窗口更稳但适应结构变化慢；不能用全样本（前视）；窗口含事件日会污染正常量估计。
- AV 是相对模型的统计异常，不是因果信息冲击。

## N07 ML/防前视
- 全样本 OLS 的 in-sample R² 属前视拟合；必须 expanding/rolling 样本外预测（每期只用过去训练）。
- 报 OOS R²（0 基准与均值基准）；常为负 → 高 in-sample R² 不代表预测能力。
- 防前视：特征只用 t 期及以前、训练严格早于测试、purged/embargo 交叉验证、特征/标签不重叠。
- 可直接用 `oos_forecast_eval`。

## N09 FE vs RE 与检验链
- F（POLS vs FE）、BP-LM（POLS vs RE）、Hausman（FE vs RE）联合判读；FE/RE 符号反转来自组间 vs 组内变异。
- panel_model(model="fe") 自动输出 tests（f_pooled_vs_fe / bp_lm_pooled_vs_re / hausman_fe_vs_re）；再跑 model="re" 报告 RE 系数。
- 年度层面变量（如 rmrf）会被年份 FE 吸收。

## N10 高维 FE / 控制变量
- 银行×时间 FE 吸收银行层面所有时变冲击；行业×时间 FE 吸收行业层面时变冲击；识别来自三维交互剩余变异。
- 结果同期变量（如违约率）是坏控制；只控制处理前、外生、非中介变量；注意自由度与聚类。

## N11 IV+DID
- 天气 IV：相关性（天气→AQI→补贴调整→不确定性）、排除性（天气不直接影响绿色研发，除补贴渠道）；第一阶段 F>10；动态效应；IV+DID 可化解预期效应/处理内生，但排除性需批判。

## N12 合成控制 SCM
- 捐赠池权重非负且和为 1，拟合处理组前期轨迹；post gap 为效应；空间安慰剂（每个捐赠池县做 SCM 比较 RMSPE 比）+ 时间安慰剂（提前时点应无效应）。

## N13 真实盈余管理 REM
- 三模型分年度（建议行业×年度）OLS：CFO/A_-1；PROD=COGS+ΔInv；DISX=销售+管理+研发。
- 残差方向：abCFO 负=销售操控；abPROD 正=过度生产；abDISX 负=削减酌量费用；REM=abPROD−abCFO−abDISX。
- 与 DA 区别：DA 操纵应计不改变现金流；REM 操纵真实活动改变现金流、成本高但隐蔽。可用 `real_earnings_management`。

## N14 应计异象（收益侧已补 CSMAR 月个股回报率/流通市值/成交额）
- 步骤：①`estimate_discretionary_accruals`（winsorize=true，按年度；TA=NI−CFO，对 1/A_{t-1}、(ΔRev−ΔRec)/A_{t-1}、PPE/A_{t-1} 回归）→ 得 DA（n=51,814，中位 0.0012、sd 0.0870、mean|DA| 0.0588、DA>0 50.85%）；②把输出路径与 `data/csmar/trd_mnth_annual.csv` 一起传给 `accrual_anomaly_test`（或手动 merge_data 再 run_python）。
- 收益侧变量：future_ret=∏(1+Mretwd_{t+1})-1（t+1 年 1–12 月，要求 nmonth_next==12）；log_size=ln(年末 Msmvosd×1000)；BM=equity/(年末 Msmvttl×1000)（>0）；mom=t 年复利收益；连续变量按年度 1%/99% 缩尾。主样本 n=45,004、5,419 家、2010–2024。
- 组合排序：DA 十组 EW：D1 0.1056→D10 0.0824，D10−D1=−0.0232（t=−1.49，Spearman −0.867）；VW：D1 0.0648、D10 0.0331，价差 −0.0266（t=−0.61）。总应计 accr 排序 EW 价差 −0.0067（t=−0.39）、VW −0.0055（t=−0.10）。
- Fama-MacBeth（15 年，每年 4 个自变量：DA/accr + log_size + bm + mom）：DA 系数 −0.0882，Newey-West t=−2.05（p=0.0404）；accr 系数 −0.0231，NW t=−0.52；控制变量 log_size −0.0415、bm +0.0415、mom −0.0056。
- 稳健样本（不要求完整 12 个月，n=48,548）：DA EW 价差 −0.0237（t=−1.41），FM DA −0.0825（t=−1.66）；补充会计业绩 FM（roa_next）：accr −0.1104（t=−5.37）。
- 结论：高 DA 组未来一年收益更低、排序近似单调、FM DA 系数在 5% 显著，方向与 Sloan(1996) 应计异象一致；总应计口径方向一致但幅度小且不显著。机制=应计持续性低于现金流、投资者功能固着/误判、盈余管理被识破、套利限制；A 股需讨论散户/壳价值/缩尾与行业中性化等局限。

## 终检要点（盲评修订）
- AMIHUD（N05）合并口径：以 Amihud 样本 60,596 为基准匹配 50,687（83.65%，未匹配 9,909）；以财务面板 58,797 为基准 86.21%（未匹配 8,110）；不得把两套混写。
- N03 地图合规：iso3 1:1 合并，不得把 HKG/MAC 的 iso3 覆盖为 CHN 再合并（fan-out）；只在底图侧映射 TWN/HKG/MAC 为中国并去重；必须提“中国标准地图/审图号”（自然资源部标准地图服务或送审）；geopandas 与 plotly 都给可运行代码。
- N11 IV+DID：静态第二阶段必须有 处理×Post（PU×Post）交互并定义处理组；动态事件期另列；引用 P032（3,168 家公司、352 城市、2003–2019，PU 上升显著降低绿色研发）并展开溢出批判。
- N12 SCM：明确写出方向（信用评分下降、次贷状态<660 占比上升），不要只写条件句；给 pre-fit（RMSPE/R²）、空间/时间安慰剂。
- 设计题 EMV：无原始序列时给可复现构造方案（词频来源/检索词、去趋势、年化与重标定公式、预期相关），并标注 RV21 是已实现波动率代理。
- OOS R² 均值基准：同时报“OOS 样本均值基准”（如 −0.0062）与“逐月训练均值基准”（如 −0.0011），主口径说明清楚。
- ANOVA/多组比较要做事后两两检验（Tukey/Bonferroni）或说明；多因子 FM/IC 要讨论多重检验（Bonferroni/FDR）。
