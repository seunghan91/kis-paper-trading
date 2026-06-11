"""
볼린저 밴드 전략

볼린저 밴드의 수축/확장과 가격 위치를 기반으로
매수/매도 타이밍을 포착하는 변동성 전략입니다.
"""

import numpy as np
import pandas as pd

from strategies.base import BaseStrategy, Signal, TradeSignal


class BollingerStrategy(BaseStrategy):
    """볼린저 밴드 반전 + 스퀴즈 전략"""

    def __init__(self, params: dict = None):
        super().__init__("볼린저 밴드 전략", params)
        self.period = self.params.get("bb_period", 20)
        self.std_dev = self.params.get("bb_std", 2.0)
        self.squeeze_threshold = self.params.get("squeeze_threshold", 3.0)

    def generate_signal(
        self,
        stock_code: str,
        stock_name: str,
        current_price: int,
        daily_data: pd.DataFrame,
        position_qty: int = 0,
        cash: float = 0,
    ) -> TradeSignal:

        if daily_data.empty or len(daily_data) < self.period + 5:
            return TradeSignal(Signal.HOLD, stock_code, stock_name, reason="데이터 부족")

        close = daily_data["stck_clpr"].astype(float)

        mid = close.rolling(window=self.period).mean()
        std = close.rolling(window=self.period).std()
        upper = mid + self.std_dev * std
        lower = mid - self.std_dev * std
        bandwidth = ((upper - lower) / mid * 100)

        curr_close = close.iloc[-1]
        prev_close = close.iloc[-2]
        curr_upper = upper.iloc[-1]
        curr_lower = lower.iloc[-1]
        curr_mid = mid.iloc[-1]
        prev_lower = lower.iloc[-2]
        prev_upper = upper.iloc[-2]
        curr_bw = bandwidth.iloc[-1]
        prev_bw = bandwidth.iloc[-2]

        pct_b = (curr_close - curr_lower) / (curr_upper - curr_lower) * 100 \
            if curr_upper != curr_lower else 50

        # 하단 반등 매수: 가격이 하단 밑에서 다시 올라옴
        if prev_close <= prev_lower and curr_close > curr_lower:
            qty = self.calculate_quantity(current_price, cash, pct=0.15)
            if qty > 0 and position_qty == 0:
                return TradeSignal(
                    Signal.BUY, stock_code, stock_name,
                    price=current_price, quantity=qty,
                    reason=f"볼린저 하단 반등 (%B: {pct_b:.0f}%)",
                    confidence=0.65,
                )

        # 스퀴즈 후 상향 돌파: 밴드폭이 좁았다가 상단 돌파
        is_squeeze = curr_bw < self.squeeze_threshold
        expanding = curr_bw > prev_bw
        if prev_close <= prev_upper and curr_close > curr_upper and expanding:
            qty = self.calculate_quantity(current_price, cash, pct=0.15)
            confidence = 0.8 if is_squeeze else 0.6
            if qty > 0 and position_qty == 0:
                return TradeSignal(
                    Signal.BUY, stock_code, stock_name,
                    price=current_price, quantity=qty,
                    reason=f"볼린저 상단 돌파{'(스퀴즈)' if is_squeeze else ''} (BW: {curr_bw:.1f}%)",
                    confidence=confidence,
                )

        # 상단 이탈 후 복귀: 과열 후 하락 전환
        if prev_close >= prev_upper and curr_close < curr_upper:
            if position_qty > 0:
                return TradeSignal(
                    Signal.SELL, stock_code, stock_name,
                    price=current_price, quantity=position_qty,
                    reason=f"볼린저 상단 복귀 (과열 해소, %B: {pct_b:.0f}%)",
                    confidence=0.6,
                )

        # 중심선 이탈 매도 (보유 중 하락세)
        if position_qty > 0 and curr_close < curr_mid and prev_close >= mid.iloc[-2]:
            return TradeSignal(
                Signal.SELL, stock_code, stock_name,
                price=current_price, quantity=position_qty,
                reason=f"볼린저 중심선 하향 이탈 (%B: {pct_b:.0f}%)",
                confidence=0.5,
            )

        return TradeSignal(
            Signal.HOLD, stock_code, stock_name,
            reason=f"%B: {pct_b:.0f}%  밴드폭: {curr_bw:.1f}%"
        )
