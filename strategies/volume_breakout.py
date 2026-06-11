"""
거래량 돌파 전략 (Volume Breakout)

전일 대비 거래량이 급증하면서 가격이 상승하면 매수,
보유 중 가격이 하락하면 매도하는 모멘텀 전략입니다.
"""

import pandas as pd

from strategies.base import BaseStrategy, Signal, TradeSignal


class VolumeBreakout(BaseStrategy):
    """거래량 급증 돌파 전략"""

    def __init__(self, params: dict = None):
        super().__init__("거래량 돌파", params)
        self.volume_multiplier = self.params.get("volume_multiplier", 2.0)
        self.price_change_min = self.params.get("price_change_min", 0.02)
        self.trailing_stop = self.params.get("trailing_stop", -0.03)
        self.lookback = self.params.get("lookback", 20)

    def generate_signal(
        self,
        stock_code: str,
        stock_name: str,
        current_price: int,
        daily_data: pd.DataFrame,
        position_qty: int = 0,
        cash: float = 0,
    ) -> TradeSignal:

        if daily_data.empty or len(daily_data) < self.lookback + 2:
            return TradeSignal(Signal.HOLD, stock_code, stock_name, reason="데이터 부족")

        close = daily_data["stck_clpr"].astype(float)
        volume = daily_data["acml_vol"].astype(float)

        today_close = close.iloc[-1]
        prev_close = close.iloc[-2]
        today_vol = volume.iloc[-1]
        avg_vol = volume.iloc[-self.lookback - 1:-1].mean()

        price_change = (today_close - prev_close) / prev_close if prev_close > 0 else 0
        vol_ratio = today_vol / avg_vol if avg_vol > 0 else 0

        # 매수: 거래량 급증 + 가격 상승
        if (vol_ratio >= self.volume_multiplier
                and price_change >= self.price_change_min
                and position_qty == 0):
            qty = self.calculate_quantity(current_price, cash, pct=0.15)
            if qty > 0:
                return TradeSignal(
                    Signal.BUY, stock_code, stock_name,
                    price=current_price, quantity=qty,
                    reason=f"거래량 돌파 (x{vol_ratio:.1f}, +{price_change:.1%})",
                    confidence=min(0.5 + vol_ratio * 0.1, 0.9),
                )

        # 매도: 보유 중 + 트레일링 스탑 또는 거래량 감소와 함께 하락
        if position_qty > 0:
            high_since_buy = close.iloc[-5:].max()
            drawdown = (current_price - high_since_buy) / high_since_buy if high_since_buy > 0 else 0

            if drawdown <= self.trailing_stop:
                return TradeSignal(
                    Signal.SELL, stock_code, stock_name,
                    price=current_price, quantity=position_qty,
                    reason=f"트레일링 스탑 ({drawdown:.1%})",
                    confidence=0.7,
                )

        return TradeSignal(
            Signal.HOLD, stock_code, stock_name,
            reason=f"대기 (거래량비 x{vol_ratio:.1f}, 변동 {price_change:+.1%})"
        )
