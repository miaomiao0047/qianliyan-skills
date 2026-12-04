#!/usr/bin/env python3
"""统一分析链路编排器 — 分析任何 A 股或大盘时自动调用。

用法:
  python full_analysis.py --code sh600498                # 个股全量分析
  python full_analysis.py --code sh600498 --name 烽火通信 --market weak --emotion 退潮
  python full_analysis.py --market-only                  # 只分析大盘

输出: full_analysis_<code>_<date>.json（结构化读数，供后续 MCP 调用 + score.py + Kronos 消费）
"""
import sys, os, json, argparse, datetime

# 技能路径
SKILL_DIR = r"C:\Users\50592\.workbuddy\skills"
FACTOR_SCRIPTS = os.path.join(SKILL_DIR, "qianliyan-factor-loader", "scripts")
DP_SCRIPTS = os.path.join(SKILL_DIR, "decision-pioneer-stock-screener", "scripts")
sys.path.insert(0, FACTOR_SCRIPTS)
sys.path.insert(0, DP_SCRIPTS)

import factor_loader as fl
import decision_indicators as di
import score as sc

def fetch_factor(code, name=""):
    """取实时快照 + 历史 K 线（641 根，覆盖 2 年+）"""
    snap = fl.get_live([code])
    row = snap.loc[code] if code in snap.index else None
    # 取 2 年日 K（走东财，避免腾讯 320 根截断）
    kline = fl.get_kline(code, "2024-01-01", datetime.date.today().strftime("%Y-%m-%d"), "close", "qfq", "pivot")
    return {"snapshot": row.to_dict() if row is not None else {}, "kline": kline}

def fetch_indicators(code):
    """GS 信号 + 紫柱活跃度（民间复刻口径）"""
    gs = di.gs_signal(code, "2024-01-01", datetime.date.today().strftime("%Y-%m-%d"))
    purple = di.purple_bar(code, "2024-01-01", datetime.date.today().strftime("%Y-%m-%d"))
    state = di.latest_state(code)
    return {"gs": gs, "purple": purple, "state": state}

def compute_chase(code, kline):
    """追高四项：高位分位 / 放量 / 5日涨幅 / 20日乖离"""
    closes = kline.dropna()
    if len(closes) < 60:
        return {"high_position": None, "high_volume": None, "surge_5d": None, "bias_20": None}
    today_close = closes.iloc[-1]
    year_high = closes.max()
    year_low = closes.min()
    high_position = (today_close - year_low) / (year_high - year_low) if year_high > year_low else 0.5
    # 放量：当日量 > 20 日均量 2 倍（用 K 线成交量近似）
    volumes = fl.get_kline(code, "2026-10-01", datetime.date.today().strftime("%Y-%m-%d"), "volume", "qfq", "pivot")
    vol_row = volumes.loc[code] if code in volumes.index else None
    high_volume = None
    if vol_row is not None and len(vol_row.dropna()) >= 20:
        v20 = vol_row.dropna().iloc[-20:].mean()
        v_today = vol_row.dropna().iloc[-1]
        high_volume = v_today > v20 * 2
    # 5 日涨幅
    if len(closes) >= 6:
        surge_5d = (today_close / closes.iloc[-6] - 1) * 100
    else:
        surge_5d = None
    # 20 日乖离
    if len(closes) >= 21:
        ma20 = closes.iloc[-20:].mean()
        bias_20 = (today_close / ma20 - 1) * 100
    else:
        bias_20 = None
    return {
        "high_position": round(high_position, 4),
        "high_volume": high_volume,
        "surge_5d": round(surge_5d, 2) if surge_5d is not None else None,
        "bias_20": round(bias_20, 2) if bias_20 is not None else None,
    }

def run_score(code, name, gs, purple, fund, market, emotion, chase):
    """决策先锋打分（纯函数）"""
    purple_val = purple if isinstance(purple, (int, float)) else 0
    fund_str = fund if isinstance(fund, str) else "unknown"
    r = sc.score(
        gs=gs or "",
        purple=purple_val,
        fund=fund_str,
        board=6, hardtech=3, leader=6, lhb=5, winrate=0,
        market=market or "neutral",
        emotion_phase=emotion or "",
        dark="无大宗",
        **{k: v for k, v in chase.items() if v is not None},
    )
    return r

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default="", help="股票代码如 sh600498")
    ap.add_argument("--name", default="", help="股票名称")
    ap.add_argument("--market", default="neutral", help="强市/中性/弱市")
    ap.add_argument("--emotion", default="", help="情绪阶段")
    ap.add_argument("--market-only", action="store_true", help="只分析大盘")
    ap.add_argument("--fund", default="unknown", help="资金四档")
    args = ap.parse_args()

    today = datetime.date.today().strftime("%Y%m%d")
    result = {"date": today, "code": args.code, "name": args.name}

    if args.market_only:
        result["mode"] = "market"
        result["note"] = "大盘分析需调用 NeoData market_breadth + sector_rank + fetch_phase"
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    result["mode"] = "stock"
    # 1. 因子取数
    factor = fetch_factor(args.code, args.name)
    result["factor"] = factor
    snap = factor["snapshot"]
    result["snapshot_summary"] = {
        "close": snap.get("close"), "pct_chg": snap.get("pct_chg"),
        "turnover": snap.get("turnover"), "vol_ratio": snap.get("vol_ratio"),
        "amount": snap.get("amount"), "mv": snap.get("mv"),
    }
    # 2. GS / 紫柱
    ind = fetch_indicators(args.code)
    result["indicators"] = ind
    # 3. 追高四项
    chase = compute_chase(args.code, factor["kline"])
    result["chase"] = chase
    # 4. 打分（fund 由 MCP 资金流结果填入）
    score_result = run_score(args.code, args.name, ind.get("gs"), ind.get("purple"), args.fund, args.market, args.emotion, chase)
    result["score"] = score_result

    out = f"full_analysis_{args.code}_{today}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    print(f"✅ 已保存: {out}")
    print(json.dumps(result.get("score", {}), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
