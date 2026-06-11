"""
MACD 전략

MACD 히스토그램 전환 시점과 시그널선 교차를 기반으로
매수/매도 타이밍을 포착하는 추세 추종 전략입니다.
"""

import numpy as np
import pandas as pd

from strategies.base import BaseStrategy, Signal, TradeSignal


class MACDStrategy(BaseStrategy):
    """MACD 히스토그램 + 시그널 교차 전략"""

    def __init__(self, params: dict = None):
        super().__init__("MACD 전략", params)
        self.fast = self.params.get("fast", 12)
        self.slow = self.params.get("slow", 26)
        self.signal_period = self.params.get("signal_period", 9)

    def generate_signal(
        self,
        stock_code: str,
        stock_name: str,
        current_price: int,
        daily_data: pd.DataFrame,
        position_qty: int = 0,
        cash: float = 0,
    ) -> TradeSignal:

        min_len = self.slow + self.signal_period + 2
        if daily_data.empty or len(daily_data) < min_len:
            return TradeSignal(Signal.HOLD, stock_code, stock_name, reason="데이터 부족")

        close = daily_data["stck_clpr"].astype(float)

        ema_fast = close.ewm(span=self.fast, adjust=False).mean()
        ema_slow = close.ewm(span=self.slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=self.signal_period, adjust=False).mean()
        histogram = macd_line - signal_line

        curr_hist = histogram.iloc[-1]
        prev_hist = histogram.iloc[-2]
        curr_macd = macd_line.iloc[-1]
        prev_macd = macd_line.iloc[-2]
        curr_signal = signal_line.iloc[-1]
        prev_signal = signal_line.iloc[-2]

        # MACD 상향돌파 (골든크로스) + 히스토그램 양전환
        if prev_macd <= prev_signal and curr_macd > curr_signal:
            confidence = 0.7
            if curr_hist > 0 and prev_hist <= 0:
                confidence = 0.85

            qty = self.calculate_quantity(current_price, cash, pct=0.2)
            if qty > 0 and position_qty == 0:
                return TradeSignal(
                    Signal.BUY, stock_code, stock_name,
                    price=current_price, quantity=qty,
                    reason=f"MACD 골든크로스 (MACD:{curr_macd:.0f} > Signal:{curr_signal:.0f})",
                    confidence=confidence,
                )

        # MACD 하향돌파 (데드크로스)
        if prev_macd >= prev_signal and curr_macd < curr_signal:
            if position_qty > 0:
                return TradeSignal(
                    Signal.SELL, stock_code, stock_name,
                    price=current_price, quantity=position_qty,
                    reason=f"MACD 데드크로스 (MACD:{curr_macd:.0f} < Signal:{curr_signal:.0f})",
                    confidence=0.7,
                )

        # 히스토그램 다이버전스 (추세 약화 감지)
        if position_qty > 0 and curr_hist < prev_hist and curr_hist < histogram.iloc[-3]:
            if curr_hist < 0:
                return TradeSignal(
                    Signal.SELL, stock_code, stock_name,
                    price=current_price, quantity=position_qty,
                    reason=f"MACD 히스토그램 약화 ({curr_hist:.0f})",
                    confidence=0.55,
                )

        return TradeSignal(
            Signal.HOLD, stock_code, stock_name,
            reason=f"MACD: {curr_macd:.0f} / Signal: {curr_signal:.0f} / Hist: {curr_hist:.0f}"
        )
