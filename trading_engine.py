"""
모의투자 매매 엔진

KIS 모의투자 API를 통한 실제 주문 실행 및 포트폴리오/잔고/손익 관리를 담당합니다.
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

from auth import KISAuth
from market_data import MarketData

logger = logging.getLogger(__name__)

LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)


@dataclass
class Position:
    """보유 포지션"""
    stock_code: str
    stock_name: str
    quantity: int
    avg_price: float
    current_price: float = 0.0

    @property
    def eval_amount(self) -> float:
        return self.quantity * self.current_price

    @property
    def profit_loss(self) -> float:
        return (self.current_price - self.avg_price) * self.quantity

    @property
    def profit_rate(self) -> float:
        if self.avg_price == 0:
            return 0.0
        return (self.current_price - self.avg_price) / self.avg_price * 100


@dataclass
class OrderRecord:
    """주문 기록"""
    timestamp: str
    stock_code: str
    stock_name: str
    side: str       # buy / sell
    quantity: int
    price: float
    order_no: str = ""
    status: str = "submitted"


@dataclass
class Portfolio:
    """포트폴리오 전체 상태"""
    initial_capital: float
    cash: float
    positions: dict[str, Position] = field(default_factory=dict)
    order_history: list[OrderRecord] = field(default_factory=list)
    trade_count: int = 0

    @property
    def total_eval(self) -> float:
        pos_value = sum(p.eval_amount for p in self.positions.values())
        return self.cash + pos_value

    @property
    def total_profit_loss(self) -> float:
        return self.total_eval - self.initial_capital

    @property
    def total_profit_rate(self) -> float:
        if self.initial_capital == 0:
            return 0.0
        return self.total_profit_loss / self.initial_capital * 100


class TradingEngine:
    """KIS 모의투자 매매 엔진"""

    def __init__(self, kis_auth: KISAuth, config: dict):
        self._auth = kis_auth
        self._market = MarketData(kis_auth)
        self._config = config

        trading_cfg = config.get("trading", {})
        initial_capital = trading_cfg.get("initial_capital", 10_000_000)
        self._risk = trading_cfg.get("risk", {})

        self.portfolio = Portfolio(
            initial_capital=initial_capital,
            cash=initial_capital,
        )

    @property
    def _acct(self) -> str:
        return self._auth.env.my_acct

    @property
    def _prod(self) -> str:
        return self._auth.env.my_prod

    # ─── 주문 실행 ────────────────────────────────────────

    def buy(self, stock_code: str, stock_name: str, quantity: int,
            price: int, order_type: str = "00") -> bool:
        """
        매수 주문

        Args:
            stock_code: 종목코드
            stock_name: 종목명
            quantity: 주문수량
            price: 주문단가 (지정가 기준, 시장가면 0)
            order_type: 00=지정가, 01=시장가
        """
        if not self._check_buy_risk(stock_code, quantity, price):
            return False

        tr_id = "TTTC0012U"  # 매수 (모의: VTTC0012U 자동변환)
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "PDNO": stock_code,
            "ORD_DVSN": order_type,
            "ORD_QTY": str(quantity),
            "ORD_UNPR": str(price),
            "EXCG_ID_DVSN_CD": "KRX",
            "SLL_TYPE": "",
            "CNDT_PRIC": "",
        }

        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/order-cash",
            tr_id, "", params, post=True
        )

        if res.is_ok():
            order_no = ""
            try:
                order_no = res.body.output.get("ODNO", "") if isinstance(res.body.output, dict) else ""
            except Exception:
                pass

            order = OrderRecord(
                timestamp=datetime.now().isoformat(),
                stock_code=stock_code,
                stock_name=stock_name,
                side="buy",
                quantity=quantity,
                price=price,
                order_no=order_no,
                status="filled",
            )
            self.portfolio.order_history.append(order)
            self.portfolio.trade_count += 1
            self._update_position_buy(stock_code, stock_name, quantity, price)

            logger.info(
                "[매수] %s(%s) %d주 @ %s원 | 주문번호: %s",
                stock_name, stock_code, quantity, f"{price:,}", order_no
            )
            self._save_trade_log(order)
            return True
        else:
            logger.error("[매수 실패] %s: %s", stock_code, res.error_message())
            return False

    def sell(self, stock_code: str, stock_name: str, quantity: int,
             price: int, order_type: str = "00") -> bool:
        """
        매도 주문

        Args:
            stock_code: 종목코드
            stock_name: 종목명
            quantity: 주문수량
            price: 주문단가
            order_type: 00=지정가, 01=시장가
        """
        pos = self.portfolio.positions.get(stock_code)
        if pos is None or pos.quantity < quantity:
            logger.warning("[매도 거부] 보유수량 부족: %s", stock_code)
            return False

        tr_id = "TTTC0011U"  # 매도
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "PDNO": stock_code,
            "ORD_DVSN": order_type,
            "ORD_QTY": str(quantity),
            "ORD_UNPR": str(price),
            "EXCG_ID_DVSN_CD": "KRX",
            "SLL_TYPE": "01",
            "CNDT_PRIC": "",
        }

        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/order-cash",
            tr_id, "", params, post=True
        )

        if res.is_ok():
            order_no = ""
            try:
                order_no = res.body.output.get("ODNO", "") if isinstance(res.body.output, dict) else ""
            except Exception:
                pass

            order = OrderRecord(
                timestamp=datetime.now().isoformat(),
                stock_code=stock_code,
                stock_name=stock_name,
                side="sell",
                quantity=quantity,
                price=price,
                order_no=order_no,
                status="filled",
            )
            self.portfolio.order_history.append(order)
            self.portfolio.trade_count += 1
            self._update_position_sell(stock_code, quantity, price)

            logger.info(
                "[매도] %s(%s) %d주 @ %s원 | 주문번호: %s",
                stock_name, stock_code, quantity, f"{price:,}", order_no
            )
            self._save_trade_log(order)
            return True
        else:
            logger.error("[매도 실패] %s: %s", stock_code, res.error_message())
            return False

    # ─── 주문 정정 ────────────────────────────────────────

    def modify_order(self, order_no: str, org_no: str = "",
                     new_qty: int = 0, new_price: int = 0,
                     order_type: str = "00") -> bool:
        """
        주문 정정

        Args:
            order_no: 원주문번호
            org_no: 한국거래소전송주문조직번호 (빈값 가능)
            new_qty: 정정 수량 (0이면 전량)
            new_price: 정정 단가
            order_type: 00=지정가, 01=시장가
        """
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "KRX_FWDG_ORD_ORGNO": org_no,
            "ORGN_ODNO": order_no,
            "ORD_DVSN": order_type,
            "RVSE_CNCL_DVSN_CD": "01",
            "ORD_QTY": str(new_qty),
            "ORD_UNPR": str(new_price),
            "QTY_ALL_ORD_YN": "Y" if new_qty == 0 else "N",
            "EXCG_ID_DVSN_CD": "KRX",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/order-rvsecncl",
            "TTTC0013U", "", params, post=True
        )
        if res.is_ok():
            logger.info("[정정] 주문번호 %s → 가격 %s, 수량 %d", order_no, f"{new_price:,}", new_qty)
            return True
        logger.error("[정정 실패] %s: %s", order_no, res.error_message())
        return False

    # ─── 주문 취소 ────────────────────────────────────────

    def cancel_order(self, order_no: str, org_no: str = "",
                     quantity: int = 0) -> bool:
        """
        주문 취소

        Args:
            order_no: 원주문번호
            org_no: 한국거래소전송주문조직번호
            quantity: 취소 수량 (0이면 전량)
        """
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "KRX_FWDG_ORD_ORGNO": org_no,
            "ORGN_ODNO": order_no,
            "ORD_DVSN": "00",
            "RVSE_CNCL_DVSN_CD": "02",
            "ORD_QTY": str(quantity),
            "ORD_UNPR": "0",
            "QTY_ALL_ORD_YN": "Y" if quantity == 0 else "N",
            "EXCG_ID_DVSN_CD": "KRX",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/order-rvsecncl",
            "TTTC0013U", "", params, post=True
        )
        if res.is_ok():
            logger.info("[취소] 주문번호 %s 취소 완료", order_no)
            return True
        logger.error("[취소 실패] %s: %s", order_no, res.error_message())
        return False

    # ─── 미체결 주문 조회 ─────────────────────────────────

    def get_pending_orders(self) -> pd.DataFrame:
        """미체결 주문 조회"""
        today = datetime.today().strftime("%Y%m%d")
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "INQR_STRT_DT": today,
            "INQR_END_DT": today,
            "SLL_BUY_DVSN_CD": "00",
            "PDNO": "",
            "CCLD_DVSN": "02",
            "INQR_DVSN": "00",
            "INQR_DVSN_3": "00",
            "ORD_GNO_BRNO": "",
            "ODNO": "",
            "INQR_DVSN_1": "",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
            "EXCG_ID_DVSN_CD": "KRX",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-daily-ccld",
            "TTTC0081R", "", params
        )
        if res.is_ok() and hasattr(res.body, "output1"):
            return pd.DataFrame(res.body.output1)
        return pd.DataFrame()

    # ─── 정정/취소 가능 주문 조회 ─────────────────────────

    def get_cancelable_orders(self) -> pd.DataFrame:
        """정정/취소 가능 주문 조회"""
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "INQR_DVSN_1": "0",
            "INQR_DVSN_2": "0",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-psbl-rvsecncl",
            "TTTC8036R", "", params
        )
        if res.is_ok() and hasattr(res.body, "output"):
            return pd.DataFrame(res.body.output if isinstance(res.body.output, list) else [res.body.output])
        return pd.DataFrame()

    # ─── 잔고 조회 (API 기반) ────────────────────────────

    def sync_balance(self):
        """API에서 실제 잔고를 조회하여 포트폴리오 동기화"""
        tr_id = "TTTC8434R"
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "AFHR_FLPR_YN": "N",
            "OFL_YN": "",
            "INQR_DVSN": "02",
            "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N",
            "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-balance",
            tr_id, "", params
        )

        if res.is_ok():
            holdings = res.body.output1 if hasattr(res.body, "output1") else []
            summary = res.body.output2 if hasattr(res.body, "output2") else []

            self.portfolio.positions.clear()
            for item in (holdings if isinstance(holdings, list) else []):
                qty = int(item.get("hldg_qty", 0))
                if qty <= 0:
                    continue
                code = item.get("pdno", "")
                self.portfolio.positions[code] = Position(
                    stock_code=code,
                    stock_name=item.get("prdt_name", ""),
                    quantity=qty,
                    avg_price=float(item.get("pchs_avg_pric", 0)),
                    current_price=float(item.get("prpr", 0)),
                )

            if isinstance(summary, list) and summary:
                s = summary[0] if isinstance(summary[0], dict) else {}
                self.portfolio.cash = float(s.get("dnca_tot_amt", self.portfolio.cash))

            logger.info("잔고 동기화 완료 - 보유종목: %d, 현금: %s원",
                        len(self.portfolio.positions), f"{self.portfolio.cash:,.0f}")
        else:
            logger.error("잔고 조회 실패: %s", res.error_message())

    # ─── 주문 체결 내역 조회 ──────────────────────────────

    def get_today_orders(self) -> pd.DataFrame:
        """당일 주문 체결 내역 조회"""
        today = datetime.today().strftime("%Y%m%d")
        tr_id = "TTTC0081R"
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "INQR_STRT_DT": today,
            "INQR_END_DT": today,
            "SLL_BUY_DVSN_CD": "00",
            "PDNO": "",
            "CCLD_DVSN": "00",
            "INQR_DVSN": "00",
            "INQR_DVSN_3": "00",
            "ORD_GNO_BRNO": "",
            "ODNO": "",
            "INQR_DVSN_1": "",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
            "EXCG_ID_DVSN_CD": "KRX",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-daily-ccld",
            tr_id, "", params
        )
        if res.is_ok() and hasattr(res.body, "output1"):
            return pd.DataFrame(res.body.output1)
        return pd.DataFrame()

    # ─── 현재가 기준 포트폴리오 갱신 ──────────────────────

    def refresh_prices(self):
        """보유 종목의 현재가를 갱신"""
        codes = list(self.portfolio.positions.keys())
        if not codes:
            return
        prices = self._market.get_prices_batch(codes)
        for code, data in prices.items():
            if code in self.portfolio.positions:
                self.portfolio.positions[code].current_price = data["price"]

    # ─── 포트폴리오 리포트 ────────────────────────────────

    def report(self) -> str:
        """현재 포트폴리오 상태 텍스트 리포트"""
        self.refresh_prices()
        p = self.portfolio
        lines = [
            "=" * 60,
            f"  KIS 모의투자 포트폴리오 리포트 ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})",
            "=" * 60,
            f"  초기자본금:   {p.initial_capital:>15,.0f} 원",
            f"  현금잔고:     {p.cash:>15,.0f} 원",
            f"  총 평가금액:  {p.total_eval:>15,.0f} 원",
            f"  총 손익:      {p.total_profit_loss:>15,.0f} 원 ({p.total_profit_rate:+.2f}%)",
            f"  거래횟수:     {p.trade_count:>15d} 회",
            "-" * 60,
            f"  {'종목':>10} {'수량':>8} {'평균가':>10} {'현재가':>10} {'손익':>12} {'수익률':>8}",
            "-" * 60,
        ]
        for pos in p.positions.values():
            lines.append(
                f"  {pos.stock_name:>10} {pos.quantity:>8d} "
                f"{pos.avg_price:>10,.0f} {pos.current_price:>10,.0f} "
                f"{pos.profit_loss:>12,.0f} {pos.profit_rate:>+7.2f}%"
            )
        if not p.positions:
            lines.append("  (보유 종목 없음)")
        lines.append("=" * 60)
        return "\n".join(lines)

    # ─── 리스크 관리 ──────────────────────────────────────

    def _check_buy_risk(self, stock_code: str, quantity: int, price: int) -> bool:
        """매수 전 리스크 체크"""
        order_amount = quantity * price

        if order_amount > self.portfolio.cash:
            logger.warning("[리스크] 현금 부족: 주문금액 %s > 현금 %s",
                           f"{order_amount:,}", f"{self.portfolio.cash:,.0f}")
            return False

        max_pos_pct = self._risk.get("max_position_pct", 0.3)
        max_amount = self.portfolio.total_eval * max_pos_pct
        existing = self.portfolio.positions.get(stock_code)
        existing_amount = existing.eval_amount if existing else 0
        if existing_amount + order_amount > max_amount:
            logger.warning("[리스크] 종목 비중 초과: %s (%.1f%% > %.1f%%)",
                           stock_code,
                           (existing_amount + order_amount) / self.portfolio.total_eval * 100,
                           max_pos_pct * 100)
            return False

        max_positions = self._risk.get("max_positions", 5)
        if stock_code not in self.portfolio.positions and len(self.portfolio.positions) >= max_positions:
            logger.warning("[리스크] 최대 보유종목 수 초과 (%d)", max_positions)
            return False

        total_loss_pct = self.portfolio.total_profit_rate / 100
        max_total_loss = self._risk.get("max_total_loss_pct", -0.1)
        if total_loss_pct <= max_total_loss:
            logger.warning("[리스크] 전체 포트폴리오 손실 한도 초과 (%.2f%%)", total_loss_pct * 100)
            return False

        return True

    def check_stop_loss(self) -> list[str]:
        """손절 대상 종목 확인"""
        stop_targets = []
        max_loss = self._risk.get("max_loss_pct", -0.05)
        for code, pos in self.portfolio.positions.items():
            if pos.profit_rate / 100 <= max_loss:
                stop_targets.append(code)
                logger.warning("[손절 감지] %s(%s): %.2f%%", pos.stock_name, code, pos.profit_rate)
        return stop_targets

    # ─── 내부 유틸리티 ────────────────────────────────────

    def _update_position_buy(self, code: str, name: str, qty: int, price: float):
        if code in self.portfolio.positions:
            pos = self.portfolio.positions[code]
            total_qty = pos.quantity + qty
            pos.avg_price = (pos.avg_price * pos.quantity + price * qty) / total_qty
            pos.quantity = total_qty
        else:
            self.portfolio.positions[code] = Position(
                stock_code=code, stock_name=name,
                quantity=qty, avg_price=price, current_price=price
            )
        self.portfolio.cash -= qty * price

    def _update_position_sell(self, code: str, qty: int, price: float):
        if code in self.portfolio.positions:
            pos = self.portfolio.positions[code]
            pos.quantity -= qty
            if pos.quantity <= 0:
                del self.portfolio.positions[code]
        self.portfolio.cash += qty * price

    def _save_trade_log(self, order: OrderRecord):
        log_file = LOG_DIR / f"trades_{datetime.today().strftime('%Y%m%d')}.jsonl"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "timestamp": order.timestamp,
                "code": order.stock_code,
                "name": order.stock_name,
                "side": order.side,
                "qty": order.quantity,
                "price": order.price,
                "order_no": order.order_no,
            }, ensure_ascii=False) + "\n")
