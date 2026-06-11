"""
이동평균 교차 전략 (Moving Average Crossover)

단기 이동평균이 장기 이동평균을 상향 돌파하면 매수,
하향 돌파하면 매도하는 고전적 추세 추종 전략입니다.
"""

import pandas as pd

from strategies.base import BaseStrategy, Signal, TradeSignal


class MovingAverageCrossover(BaseStrategy):
    """이동평균 골든크로스/데드크로스 전략"""

    def __init__(self, params: dict = None):
        super().__init__("이동평균 교차", params)
        self.short_window = self.params.get("short_window", 5)
        self.long_window = self.params.get("long_window", 20)
        self.volume_threshold = self.params.get("volume_threshold", 1.5)

    def generate_signal(
        self,
        stock_code: str,
        stock_name: str,
        current_price: int,
        daily_data: pd.DataFrame,
        position_qty: int = 0,
        cash: float = 0,
    ) -> TradeSignal:

        if daily_data.empty or len(daily_data) < self.long_window + 2:
            return TradeSignal(Signal.HOLD, stock_code, stock_name, reason="데이터 부족")

        close = daily_data["stck_clpr"].astype(float)
        volume = daily_data["acml_vol"].astype(float)

        ma_short = close.rolling(self.short_window).mean()
        ma_long = close.rolling(self.long_window).mean()
        vol_ma = volume.rolling(self.long_window).mean()

        prev_short = ma_short.iloc[-2]
        prev_long = ma_long.iloc[-2]
        curr_short = ma_short.iloc[-1]
        curr_long = ma_long.iloc[-1]
        curr_vol = volume.iloc[-1]
        avg_vol = vol_ma.iloc[-1]

        # 골든크로스: 단기선이 장기선을 상향 돌파 + 거래량 확인
        if prev_short <= prev_long and curr_short > curr_long:
            vol_confirm = curr_vol > avg_vol * self.volume_threshold
            confidence = 0.8 if vol_confirm else 0.5
            qty = self.calculate_quantity(current_price, cash, pct=0.2)
            if qty > 0 and position_qty == 0:
                return TradeSignal(
                    Signal.BUY, stock_code, stock_name,
                    price=current_price, quantity=qty,
                    reason=f"골든크로스 (MA{self.short_window}>MA{self.long_window})"
                           + (" + 거래량 확인" if vol_confirm else ""),
                    confidence=confidence,
                )

        # 데드크로스: 단기선이 장기선을 하향 돌파
        if prev_short >= prev_long and curr_short < curr_long:
            if position_qty > 0:
                return TradeSignal(
                    Signal.SELL, stock_code, stock_name,
                    price=current_price, quantity=position_qty,
                    reason=f"데드크로스 (MA{self.short_window}<MA{self.long_window})",
                    confidence=0.7,
                )

        return TradeSignal(Signal.HOLD, stock_code, stock_name, reason="시그널 없음")
