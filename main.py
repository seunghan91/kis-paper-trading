#!/usr/bin/env python3
"""
KIS 모의투자 시스템 - 메인 실행 파일

HTS 수준의 종합 트레이딩 시스템:
    python main.py --mode scan          # 시세 스캔 및 시그널 확인
    python main.py --mode auto          # 자동매매 (전략 기반)
    python main.py --mode realtime      # 실시간 데이터 수집
    python main.py --mode chart 005930  # 기술적 분석 차트
    python main.py --mode info 005930   # 종목 펀더멘탈 분석
    python main.py --mode account       # 계좌 현황 (잔고/예수금)
    python main.py --mode orderbook 005930  # 호가창
    python main.py --mode orders        # 주문/체결 내역
    python main.py --mode pending       # 미체결 주문 조회
    python main.py --mode market        # 시장 종합 현황
    python main.py --mode watchlist     # 관심종목 대시보드
    python main.py --mode profit        # 기간 실현손익
    python main.py --mode report        # 포트폴리오 리포트
"""

import argparse
import logging
import sys
import time
from pathlib import Path

import yaml

from auth import KISAuth
from market_data import MarketData
from trading_engine import TradingEngine
from strategies import get_strategy
from strategies.base import Signal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("main")


def load_config() -> dict:
    cfg_path = Path(__file__).parent / "config" / "settings.yaml"
    with open(cfg_path, encoding="UTF-8") as f:
        return yaml.load(f, Loader=yaml.FullLoader)


def setup_auth(config: dict) -> KISAuth:
    auth = KISAuth()
    trading_cfg = config.get("trading", {})
    mode = trading_cfg.get("mode", "vps")
    product = trading_cfg.get("product", "01")
    logger.info("인증 시작 (mode=%s, product=%s)", mode, product)
    auth.auth(svr=mode, product=product)
    return auth


def get_watchlist(config: dict) -> list[dict]:
    return config.get("trading", {}).get("watchlist", [])


# ═══════════════════════════════════════════════════════════
# 시세 스캔 + 시그널
# ═══════════════════════════════════════════════════════════

def mode_scan(config: dict, args):
    auth = setup_auth(config)
    market = MarketData(auth)
    engine = TradingEngine(auth, config)
    engine.sync_balance()

    trading_cfg = config.get("trading", {})
    watchlist = get_watchlist(config)
    strategy_cfg = trading_cfg.get("strategy", {})
    strategy = get_strategy(strategy_cfg.get("name", "moving_average_crossover"),
                            strategy_cfg.get("params", {}))

    print("\n" + "=" * 70)
    print(f"  시세 스캔 - 전략: {strategy.name}")
    print("=" * 70)

    for item in watchlist:
        code, name = item["code"], item["name"]
        price_df = market.get_price(code)
        if price_df.empty:
            continue
        current_price = int(price_df.iloc[0].get("stck_prpr", 0))
        daily_df = market.get_daily_price(code)
        pos = engine.portfolio.positions.get(code)
        pos_qty = pos.quantity if pos else 0

        signal = strategy.generate_signal(
            code, name, current_price, daily_df,
            position_qty=pos_qty, cash=engine.portfolio.cash,
        )
        marker = {Signal.BUY: ">>> 매수", Signal.SELL: "<<< 매도", Signal.HOLD: "--- 대기"}
        print(f"\n  [{marker[signal.signal]}] {name}({code})")
        print(f"    현재가: {current_price:>10,}원  |  사유: {signal.reason}")
        if signal.signal != Signal.HOLD:
            print(f"    수량: {signal.quantity}주  |  확신도: {signal.confidence:.0%}")
        auth.smart_sleep()

    print("\n" + engine.report())


# ═══════════════════════════════════════════════════════════
# 자동매매
# ═══════════════════════════════════════════════════════════

def mode_auto(config: dict, args):
    auth = setup_auth(config)
    market = MarketData(auth)
    engine = TradingEngine(auth, config)

    watchlist = get_watchlist(config)
    strategy_cfg = config.get("trading", {}).get("strategy", {})
    strategy = get_strategy(strategy_cfg.get("name", "moving_average_crossover"),
                            strategy_cfg.get("params", {}))

    logger.info("자동매매 시작 - 전략: %s, 종목: %s", strategy.name, [w["name"] for w in watchlist])

    cycle = 0
    try:
        while True:
            cycle += 1
            logger.info("===== 사이클 #%d =====", cycle)
            engine.sync_balance()
            engine.refresh_prices()

            for code in engine.check_stop_loss():
                pos = engine.portfolio.positions.get(code)
                if pos:
                    price_df = market.get_price(code)
                    if not price_df.empty:
                        engine.sell(code, pos.stock_name, pos.quantity,
                                    int(price_df.iloc[0].get("stck_prpr", 0)), "01")
                    auth.smart_sleep()

            for item in watchlist:
                code, name = item["code"], item["name"]
                price_df = market.get_price(code)
                if price_df.empty:
                    continue
                current_price = int(price_df.iloc[0].get("stck_prpr", 0))
                daily_df = market.get_daily_price(code)
                pos = engine.portfolio.positions.get(code)

                signal = strategy.generate_signal(
                    code, name, current_price, daily_df,
                    position_qty=pos.quantity if pos else 0,
                    cash=engine.portfolio.cash,
                )
                if signal.signal == Signal.BUY and signal.quantity > 0 and signal.confidence >= 0.5:
                    engine.buy(code, name, signal.quantity, signal.price)
                elif signal.signal == Signal.SELL and signal.quantity > 0 and signal.confidence >= 0.5:
                    engine.sell(code, name, signal.quantity, signal.price)
                auth.smart_sleep()

            print(engine.report())
            logger.info("다음 사이클까지 300초 대기...")
            time.sleep(300)
    except KeyboardInterrupt:
        logger.info("자동매매 종료")
        print(engine.report())


# ═══════════════════════════════════════════════════════════
# 실시간 데이터
# ═══════════════════════════════════════════════════════════

def mode_realtime(config: dict, args):
    auth = setup_auth(config)
    auth.auth_ws(svr=config.get("trading", {}).get("mode", "vps"))

    from realtime import RealtimeDataCollector
    collector = RealtimeDataCollector(auth)
    codes = [w["code"] for w in get_watchlist(config)]

    collector.subscribe_tick(codes)
    collector.subscribe_orderbook(codes)

    def on_tick(code, data):
        price = data.get("STCK_PRPR", "?")
        vol = data.get("CNTG_VOL", "?")
        change = data.get("PRDY_CTRT", "?")
        print(f"[체결] {code} | {price:>10} | 체결량: {vol:>8} | {change:>+6}%")

    def on_orderbook(code, data):
        ask1 = data.get("ASKP1", "?")
        bid1 = data.get("BIDP1", "?")
        print(f"[호가] {code} | 매도1: {ask1:>10} | 매수1: {bid1:>10}")

    def on_notice(data):
        stock = data.get("STCK_SHRN_ISCD", data.get("PDNO", "?"))
        side = "매수" if data.get("SELN_BYOV_CLS") == "02" else "매도"
        print(f"[체결통보] {stock} {side} {data.get('CNTG_QTY', '?')}주 @ {data.get('CNTG_UNPR', '?')}원")

    collector.on_tick(on_tick)
    collector.on_orderbook(on_orderbook)
    collector.on_notice(on_notice)

    logger.info("실시간 수집 시작 - %s", codes)
    collector.start()


# ═══════════════════════════════════════════════════════════
# 실시간 브릿지 (KIS WebSocket → Rails ActionCable)
# ═══════════════════════════════════════════════════════════

def mode_realtime_bridge(config: dict, args):
    auth = setup_auth(config)
    trading_mode = config.get("trading", {}).get("mode", "vps")
    auth.auth_ws(svr=trading_mode)

    from realtime_bridge import RealtimeBridge

    rails_url = getattr(args, "rails_url", None) or "http://localhost:3100"
    bridge = RealtimeBridge(auth, rails_url=rails_url)

    codes = [w["code"] for w in get_watchlist(config)]

    print()
    print("=" * 60)
    print("  KIS 실시간 → Rails 브릿지")
    print("=" * 60)
    print(f"  모드: {trading_mode}")
    print(f"  종목: {', '.join(codes)}")
    print(f"  Rails: {rails_url}")
    print("=" * 60)
    print("  Ctrl+C로 종료")
    print()

    try:
        bridge.start(
            stock_codes=codes,
            subscribe_orderbook=True,
            hts_id=None,
        )
    except KeyboardInterrupt:
        bridge.stop()
        print(f"\n브릿지 종료. 통계: {bridge.stats}")


# ═══════════════════════════════════════════════════════════
# 기술적 분석 차트
# ═══════════════════════════════════════════════════════════

def mode_chart(config: dict, args):
    auth = setup_auth(config)
    from chart import ChartAnalyzer
    analyzer = ChartAnalyzer(auth)

    codes = _resolve_codes(config, args)
    period = getattr(args, "period", "D") or "D"

    for code, name in codes:
        analyzer.print_chart(code, name, rows=30, period=period)
        auth.smart_sleep()


# ═══════════════════════════════════════════════════════════
# 종목 펀더멘탈 분석
# ═══════════════════════════════════════════════════════════

def mode_info(config: dict, args):
    auth = setup_auth(config)
    from stock_info import StockInfo
    si = StockInfo(auth)

    codes = _resolve_codes(config, args)
    for code, name in codes:
        si.print_analysis(code, name)


# ═══════════════════════════════════════════════════════════
# 계좌 현황
# ═══════════════════════════════════════════════════════════

def mode_account(config: dict, args):
    auth = setup_auth(config)
    from account import AccountManager
    acct = AccountManager(auth)
    acct.print_account_report()


# ═══════════════════════════════════════════════════════════
# 호가창
# ═══════════════════════════════════════════════════════════

def mode_orderbook(config: dict, args):
    auth = setup_auth(config)
    from account import AccountManager
    acct = AccountManager(auth)

    codes = _resolve_codes(config, args)
    for code, name in codes:
        acct.print_orderbook(code, name)
        auth.smart_sleep()


# ═══════════════════════════════════════════════════════════
# 주문/체결 내역
# ═══════════════════════════════════════════════════════════

def mode_orders(config: dict, args):
    auth = setup_auth(config)
    from account import AccountManager
    acct = AccountManager(auth)
    days = getattr(args, "days", 1) or 1
    acct.print_order_history(days=days)


# ═══════════════════════════════════════════════════════════
# 미체결 주문
# ═══════════════════════════════════════════════════════════

def mode_pending(config: dict, args):
    auth = setup_auth(config)
    engine = TradingEngine(auth, config)

    pending = engine.get_pending_orders()
    print()
    print("=" * 78)
    print("  미체결 주문 목록")
    print("=" * 78)

    if pending.empty:
        print("  미체결 주문이 없습니다.")
    else:
        cols = [c for c in ["odno", "pdno", "prdt_name", "sll_buy_dvsn_cd_name",
                             "ord_qty", "ord_unpr", "tot_ccld_qty",
                             "ord_dvsn_name"] if c in pending.columns]
        if cols:
            renamed = pending[cols].rename(columns={
                "odno": "주문번호", "pdno": "종목코드", "prdt_name": "종목명",
                "sll_buy_dvsn_cd_name": "매매", "ord_qty": "주문수량",
                "ord_unpr": "주문가", "tot_ccld_qty": "체결수량",
                "ord_dvsn_name": "주문유형",
            })
            print(renamed.to_string(index=False))
        else:
            print(pending.to_string(index=False))
    print("=" * 78)

    # 취소 가능 주문도 표시
    cancelable = engine.get_cancelable_orders()
    if not cancelable.empty:
        print("\n─── 정정/취소 가능 주문 ───")
        print(cancelable.to_string(index=False))


# ═══════════════════════════════════════════════════════════
# 시장 종합 현황
# ═══════════════════════════════════════════════════════════

def mode_market(config: dict, args):
    auth = setup_auth(config)
    market = MarketData(auth)
    market.print_market_overview()


# ═══════════════════════════════════════════════════════════
# 관심종목 대시보드
# ═══════════════════════════════════════════════════════════

def mode_watchlist(config: dict, args):
    auth = setup_auth(config)
    market = MarketData(auth)

    watchlist = get_watchlist(config)
    print()
    print("=" * 78)
    print("  관심종목 대시보드")
    print("=" * 78)
    print(f"  {'종목명':>10} {'코드':>8} {'현재가':>10} {'전일비':>10} {'등락률':>8} "
          f"{'거래량':>12} {'시가':>10} {'고가':>10} {'저가':>10}")
    print("  " + "-" * 92)

    for item in watchlist:
        code, name = item["code"], item["name"]
        df = market.get_price(code)
        if df.empty:
            print(f"  {name:>10} {code:>8}  -- 데이터 없음 --")
            continue

        r = df.iloc[0]
        price = int(r.get("stck_prpr", 0))
        change = int(r.get("prdy_vrss", 0))
        rate = float(r.get("prdy_ctrt", 0))
        vol = int(r.get("acml_vol", 0))
        opn = int(r.get("stck_oprc", 0))
        high = int(r.get("stck_hgpr", 0))
        low = int(r.get("stck_lwpr", 0))

        sign = "+" if change >= 0 else ""
        print(f"  {name:>10} {code:>8} {price:>10,} {sign}{change:>9,} {rate:>+7.2f}% "
              f"{vol:>12,} {opn:>10,} {high:>10,} {low:>10,}")
        auth.smart_sleep()

    print("=" * 78)

    # 간단 차트 시그널도 함께 표시
    from chart import ChartAnalyzer
    analyzer = ChartAnalyzer(auth)

    print("\n─── 기술적 지표 요약 ───")
    print(f"  {'종목명':>10} {'RSI':>6} {'MACD':>10} {'MA정배열':>8} {'BB위치':>8}")
    print("  " + "-" * 50)

    for item in watchlist:
        code, name = item["code"], item["name"]
        data = analyzer.analyze(code, name)
        if not data:
            continue

        import numpy as np
        rsi_val = data["rsi"].iloc[-1]
        macd_h = data["macd"]["histogram"].iloc[-1]
        ma5 = data["ma5"].iloc[-1]
        ma20 = data["ma20"].iloc[-1]
        ma60 = data["ma60"].iloc[-1]
        close = data["close"].iloc[-1]
        bb_upper = data["bb"]["upper"].iloc[-1]
        bb_lower = data["bb"]["lower"].iloc[-1]

        ma_status = "정배열" if ma5 > ma20 > ma60 else "역배열" if ma5 < ma20 < ma60 else "혼조"
        bb_pos = (close - bb_lower) / (bb_upper - bb_lower) * 100 if bb_upper != bb_lower else 50

        rsi_str = f"{rsi_val:.0f}" if not np.isnan(rsi_val) else "N/A"
        macd_str = f"{macd_h:+,.0f}" if not np.isnan(macd_h) else "N/A"
        bb_str = f"{bb_pos:.0f}%" if not np.isnan(bb_pos) else "N/A"

        print(f"  {name:>10} {rsi_str:>6} {macd_str:>10} {ma_status:>8} {bb_str:>8}")
        auth.smart_sleep()

    print("=" * 78)


# ═══════════════════════════════════════════════════════════
# 기간 실현 손익
# ═══════════════════════════════════════════════════════════

def mode_profit(config: dict, args):
    auth = setup_auth(config)
    from account import AccountManager
    acct = AccountManager(auth)
    days = getattr(args, "days", 30) or 30
    acct.print_period_profit(days=days)


# ═══════════════════════════════════════════════════════════
# 포트폴리오 리포트
# ═══════════════════════════════════════════════════════════

def mode_report(config: dict, args):
    auth = setup_auth(config)
    engine = TradingEngine(auth, config)
    engine.sync_balance()
    print(engine.report())


# ═══════════════════════════════════════════════════════════
# 유틸리티
# ═══════════════════════════════════════════════════════════

def _resolve_codes(config: dict, args) -> list[tuple[str, str]]:
    """args.code가 있으면 해당 종목, 없으면 관심종목 전체"""
    code = getattr(args, "code", None)
    if code:
        watchlist = get_watchlist(config)
        name = next((w["name"] for w in watchlist if w["code"] == code), code)
        return [(code, name)]
    return [(w["code"], w["name"]) for w in get_watchlist(config)]


# ═══════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="KIS 모의투자 시스템 - HTS 기능 탑재",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
사용 예시:
  python main.py --mode watchlist            관심종목 대시보드
  python main.py --mode chart --code 005930  삼성전자 차트 분석
  python main.py --mode info --code 005930   삼성전자 펀더멘탈 분석
  python main.py --mode orderbook --code 005930  삼성전자 호가창
  python main.py --mode account              계좌 현황
  python main.py --mode orders --days 7      7일간 체결내역
  python main.py --mode market               시장 종합 현황
  python main.py --mode auto                 자동매매 시작
        """,
    )
    parser.add_argument(
        "--mode", type=str, default="watchlist",
        choices=[
            "scan", "auto", "realtime", "realtime-bridge",
            "chart", "info", "account", "orderbook",
            "orders", "pending", "market",
            "watchlist", "profit", "report",
        ],
        help="실행 모드",
    )
    parser.add_argument("--code", type=str, default=None, help="종목코드 (예: 005930)")
    parser.add_argument("--period", type=str, default="D", choices=["D", "W", "M"],
                        help="차트 기간 (D=일, W=주, M=월)")
    parser.add_argument("--days", type=int, default=None, help="조회 일수")
    parser.add_argument("--rails-url", type=str, default="http://localhost:3100",
                        help="Rails 서버 URL (realtime-bridge 모드용)")

    args = parser.parse_args()
    config = load_config()

    modes = {
        "scan": mode_scan,
        "auto": mode_auto,
        "realtime": mode_realtime,
        "realtime-bridge": mode_realtime_bridge,
        "chart": mode_chart,
        "info": mode_info,
        "account": mode_account,
        "orderbook": mode_orderbook,
        "orders": mode_orders,
        "pending": mode_pending,
        "market": mode_market,
        "watchlist": mode_watchlist,
        "profit": mode_profit,
        "report": mode_report,
    }
    modes[args.mode](config, args)


if __name__ == "__main__":
    main()
