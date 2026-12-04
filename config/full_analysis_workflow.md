# 全量分析自动链路（2026-12-04 游子定）

## 触发条件
用户说「分析 XX」「分析大盘」「复盘」「全面看 XX」——不限定关键词，只要涉及证券分析就自动跑全链路。

## 链路（按顺序执行，期权除外）

### 第 1 步：大盘环境（必做，分析个股和复盘时都做）
- NeoData `market_breadth` → 上涨/下跌家数、涨停跌停、上涨占比
- NeoData `quote_and_kline` 000001.SH/399001.SZ/399006.SZ → 三大指数近 10 日 K 线
- NeoData `sector_rank` plate + concept → 领涨板块
- `fetch_phase.py --date <today>` → 情绪六阶段读数 → `_market_phase.judge()` 判阶段
- 输出：牛熊环境 + 情绪阶段 + pool_cap

### 第 2 步：个股因子取数（`full_analysis.py`）
- 因子加载器 `get_live` + `get_kline`（2 年日 K，走东财防截断）
- `decision_indicators` → GS 信号 + 紫柱活跃度（复刻口径）
- 追高四项：高位分位 / 放量 / 5 日涨幅 / 20 日乖离
- 输出：结构化 JSON

### 第 3 步：资金与机构（NeoData MCP）
- `fund_flow` → 主力净流入/超大单/大单/5 日净买
- `margin` → 融资余额/融券/两融差额
- `block_trade` → 大宗交易（暗盘代理）
- `top_traders` → 龙虎榜（席位/游资/机构专用）
- `shareholder` → 十大股东/户数/机构持仓/高管增减持

### 第 4 步：ESG + 一致预期（补缺）
- `esg_ratings`（NeoData）或 `data_esg`（westock，中证+聚源）→ ESG 评级
- `data_consensus`（westock）→ 机构一致预期 EPS/目标价/评级
- 这两项是 2026-12-04 新接的，以前没自动调

### 第 5 步：决策先锋打分（`score.py` 纯函数）
- 共振分（GS + 紫柱 + 资金四档）
- 精筛五项（板块/硬科技/抱团/龙虎/胜率）
- 追高降级（任一命中 A→B）+ 扣分（合取 −10）
- 情绪缩放（E1/E2/E3）+ pool_cap 截断
- 输出：A/B/C 档 + 分数构成 + reasons

### 第 6 步：Kronos K 线预测
- `kronos_predict.py --symbol <code> --name <name> --code <code>`
- 默认零样本（游子定，除非点名微调）
- 输出：未来 20 日 OHLC + 蜡烛图

### 第 7 步：财联社消息面
- `cls_fetch.py --pages 3` → 电报 JSON
- `cls_context.py` → 出货兑现信号 + 板块效应
- **不进打分**，只作证据（游子定硬规矩）

### 第 8 步：HTML 报告
- 汇总以上全部，产出 HTML（浅底深字研报风）
- ECharts 画图，JS 自检（`node --check`）
- 末尾附固定免责声明

## 不自动调用的（游子定）
- **期权**：需用户明确说「期权」「 Greeks」「隐含波动率」才调

## 可能干扰分析的（游子授权去掉）
- **ESG**：短线交易分析时 ESG 不影响打分，只在长期/质地分析时引用；短线分析报告里 ESG 一笔带过不展开
- **一致预期**：短线分析只看最新评级和目标价，不展开逐分析师预测
- **逆向工程 / ComfyUI / find-skills**：与证券分析无关，不调

## 大盘分析特殊链路
只跑第 1 步 + 第 7 步（财联社板块效应）+ 历史相似形态回测（`_fh_analysis/backtest_similarity.py`），不出个股打分。
