"""
RSI(상대강도지수) 기반 전략

RSI가 과매도 구간(기본 30 이하)에 진입하면 매수,
과매수 구간(기본 70 이상)에 진입하면 매도하는 역추세 전략입니다.
"""

import numpy as np
import pandas as pd

from strategies.base import BaseStrategy, Signal, TradeSignal


class RSIStrategy(BaseStrategy):
    """RSI 과매도/과매수 전략"""

    def __init__(self, params: dict = None):
        super().__init__("RSI 전략", params)
        self.period = self.params.get("rsi_period", 14)
        self.oversold = self.params.get("oversold", 30)
        self.overbought = self.params.get("overbought", 70)

    @staticmethod
    def _calc_rsi(series: pd.Series, period: int = 14) -> pd.Series:
        delta = series.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = (-delta).where(delta < 0, 0.0)

        avg_gain = gain.rolling(window=period, min_periods=period).mean()
        avg_loss = loss.rolling(window=period, min_periods=period).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))
        return rsi

    def generate_signal(
        self,
        stock_code: str,
        stock_name: str,
        current_price: int,
        daily_data: pd.DataFrame,
        position_qty: int = 0,
        cash: float = 0,
    ) -> TradeSignal:

        if daily_data.empty or len(daily_data) < self.period + 2:
            return TradeSignal(Signal.HOLD, stock_code, stock_name, reason="데이터 부족")

        close = daily_data["stck_clpr"].astype(float)
        rsi = self._calc_rsi(close, self.period)

        current_rsi = rsi.iloc[-1]
        prev_rsi = rsi.iloc[-2]

        if np.isnan(current_rsi):
            return TradeSignal(Signal.HOLD, stock_code, stock_name, reason="RSI 계산 불가")

        # 과매도 → 반등 진입
        if prev_rsi <= self.oversold and current_rsi > self.oversold:
            qty = self.calculate_quantity(current_price, cash, pct=0.15)
            if qty > 0 and position_qty == 0:
                return TradeSignal(
                    Signal.BUY, stock_code, stock_name,
                    price=current_price, quantity=qty,
                    reason=f"RSI 과매도 반등 ({current_rsi:.1f})",
                    confidence=0.65,
                )

        # 과매수 → 하락 전환
        if prev_rsi >= self.overbought and current_rsi < self.overbought:
            if position_qty > 0:
                return TradeSignal(
                    Signal.SELL, stock_code, stock_name,
                    price=current_price, quantity=position_qty,
                    reason=f"RSI 과매수 하락 ({current_rsi:.1f})",
                    confidence=0.6,
                )

        return TradeSignal(
            Signal.HOLD, stock_code, stock_name,
            reason=f"RSI {current_rsi:.1f} (대기)"
        )
