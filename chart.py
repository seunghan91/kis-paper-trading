"""
기술적 분석 차트 모듈

캔들 차트, 이동평균(MA), MACD, 볼린저밴드, RSI, 스토캐스틱 등
주요 기술적 지표를 계산하고 터미널에서 시각화합니다.
"""

import logging
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from auth import KISAuth
from market_data import MarketData

logger = logging.getLogger(__name__)


# ─── 기술적 지표 계산 ────────────────────────────────────

class TechnicalIndicators:
    """기술적 지표 계산 유틸리티"""

    @staticmethod
    def sma(series: pd.Series, period: int) -> pd.Series:
        """단순이동평균 (SMA)"""
        return series.rolling(window=period, min_periods=1).mean()

    @staticmethod
    def ema(series: pd.Series, period: int) -> pd.Series:
        """지수이동평균 (EMA)"""
        return series.ewm(span=period, adjust=False).mean()

    @staticmethod
    def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> dict:
        """MACD (Moving Average Convergence Divergence)"""
        ema_fast = series.ewm(span=fast, adjust=False).mean()
        ema_slow = series.ewm(span=slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line
        return {"macd": macd_line, "signal": signal_line, "histogram": histogram}

    @staticmethod
    def bollinger_bands(series: pd.Series, period: int = 20, std_dev: float = 2.0) -> dict:
        """볼린저 밴드"""
        mid = series.rolling(window=period).mean()
        std = series.rolling(window=period).std()
        return {
            "upper": mid + std_dev * std,
            "middle": mid,
            "lower": mid - std_dev * std,
            "bandwidth": ((mid + std_dev * std) - (mid - std_dev * std)) / mid * 100,
        }

    @staticmethod
    def rsi(series: pd.Series, period: int = 14) -> pd.Series:
        """RSI (Relative Strength Index)"""
        delta = series.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = (-delta).where(delta < 0, 0.0)
        avg_gain = gain.rolling(window=period, min_periods=period).mean()
        avg_loss = loss.rolling(window=period, min_periods=period).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        return 100 - (100 / (1 + rs))

    @staticmethod
    def stochastic(high: pd.Series, low: pd.Series, close: pd.Series,
                   k_period: int = 14, d_period: int = 3) -> dict:
        """스토캐스틱 오실레이터"""
        lowest = low.rolling(window=k_period).min()
        highest = high.rolling(window=k_period).max()
        k = (close - lowest) / (highest - lowest) * 100
        d = k.rolling(window=d_period).mean()
        return {"K": k, "D": d}

    @staticmethod
    def atr(high: pd.Series, low: pd.Series, close: pd.Series,
            period: int = 14) -> pd.Series:
        """ATR (Average True Range)"""
        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        return tr.rolling(window=period).mean()

    @staticmethod
    def vwap(high: pd.Series, low: pd.Series, close: pd.Series,
             volume: pd.Series) -> pd.Series:
        """VWAP (Volume Weighted Average Price)"""
        typical_price = (high + low + close) / 3
        cumvol = volume.cumsum()
        cumtp = (typical_price * volume).cumsum()
        return cumtp / cumvol

    @staticmethod
    def williams_r(high: pd.Series, low: pd.Series, close: pd.Series,
                   period: int = 14) -> pd.Series:
        """Williams %R"""
        highest = high.rolling(window=period).max()
        lowest = low.rolling(window=period).min()
        return (highest - close) / (highest - lowest) * -100

    @staticmethod
    def obv(close: pd.Series, volume: pd.Series) -> pd.Series:
        """OBV (On Balance Volume)"""
        direction = np.where(close > close.shift(1), 1, np.where(close < close.shift(1), -1, 0))
        return (volume * direction).cumsum()


# ─── 차트 데이터 분석 ────────────────────────────────────

class ChartAnalyzer:
    """차트 분석 및 터미널 시각화"""

    def __init__(self, kis_auth: KISAuth):
        self._market = MarketData(kis_auth)
        self.ti = TechnicalIndicators()

    def analyze(self, stock_code: str, stock_name: str = "",
                period: str = "D", days: int = 60) -> dict:
        """
        종목 기술적 분석 수행

        Args:
            stock_code: 종목코드
            stock_name: 종목명
            period: D=일봉, W=주봉, M=월봉
            days: 조회 일수
        """
        df = self._market.get_daily_price(stock_code, period)
        if df.empty or len(df) < 5:
            logger.error("차트 데이터 부족: %s", stock_code)
            return {}

        close = df["stck_clpr"].astype(float)
        high = df["stck_hgpr"].astype(float)
        low = df["stck_lwpr"].astype(float)
        opn = df["stck_oprc"].astype(float)
        vol = df["acml_vol"].astype(float)

        result = {
            "code": stock_code,
            "name": stock_name,
            "df": df,
            "close": close,
            "high": high,
            "low": low,
            "open": opn,
            "volume": vol,
            "ma5": self.ti.sma(close, 5),
            "ma20": self.ti.sma(close, 20),
            "ma60": self.ti.sma(close, 60),
            "ma120": self.ti.sma(close, 120),
            "ema12": self.ti.ema(close, 12),
            "ema26": self.ti.ema(close, 26),
            "macd": self.ti.macd(close),
            "bb": self.ti.bollinger_bands(close),
            "rsi": self.ti.rsi(close),
            "stoch": self.ti.stochastic(high, low, close),
            "atr": self.ti.atr(high, low, close),
            "obv": self.ti.obv(close, vol),
        }

        if len(close) >= 5:
            result["williams_r"] = self.ti.williams_r(high, low, close)
        if len(vol) > 0:
            result["vwap"] = self.ti.vwap(high, low, close, vol)

        return result

    def print_chart(self, stock_code: str, stock_name: str = "",
                    rows: int = 30, period: str = "D"):
        """터미널에 차트 + 지표 출력"""
        data = self.analyze(stock_code, stock_name, period)
        if not data:
            print(f"  {stock_code} 데이터를 가져올 수 없습니다.")
            return data

        close = data["close"]
        high = data["high"]
        low = data["low"]
        opn = data["open"]
        vol = data["volume"]
        dates = data["df"]["stck_bsop_date"]

        n = min(rows, len(close))
        tail_close = close.tail(n).values
        tail_high = high.tail(n).values
        tail_low = low.tail(n).values
        tail_open = opn.tail(n).values
        tail_vol = vol.tail(n).values
        tail_dates = dates.tail(n).values

        current = tail_close[-1]
        prev = tail_close[-2] if n >= 2 else current
        change = current - prev
        change_pct = change / prev * 100 if prev != 0 else 0

        print()
        print("=" * 78)
        print(f"  {stock_name}({stock_code})  {period}봉 차트")
        print(f"  현재가: {current:,.0f}원  전일대비: {change:+,.0f} ({change_pct:+.2f}%)")
        print("=" * 78)

        # 미니 캔들 차트 (터미널)
        self._print_candle_chart(tail_close, tail_high, tail_low, tail_open, tail_dates, width=70)

        # 거래량 막대
        self._print_volume_bar(tail_vol, tail_dates, width=70)

        # 이동평균
        print("\n─── 이동평균선 ───")
        for label, key in [("MA5", "ma5"), ("MA20", "ma20"), ("MA60", "ma60"), ("MA120", "ma120")]:
            val = data[key].iloc[-1]
            if not np.isnan(val):
                diff = (current - val) / val * 100
                arrow = "▲" if current > val else "▼"
                print(f"  {label:>6}: {val:>12,.0f}  {arrow} {diff:+.2f}%")

        # MACD
        macd_data = data["macd"]
        macd_val = macd_data["macd"].iloc[-1]
        signal_val = macd_data["signal"].iloc[-1]
        hist_val = macd_data["histogram"].iloc[-1]
        if not np.isnan(macd_val):
            print("\n─── MACD ───")
            print(f"  MACD:   {macd_val:>10,.1f}")
            print(f"  Signal: {signal_val:>10,.1f}")
            print(f"  Hist:   {hist_val:>10,.1f}  {'▲ 상승추세' if hist_val > 0 else '▼ 하락추세'}")
            self._print_histogram(macd_data["histogram"].tail(n).values, width=60)

        # 볼린저 밴드
        bb = data["bb"]
        if not np.isnan(bb["upper"].iloc[-1]):
            print("\n─── 볼린저 밴드 ───")
            print(f"  상단: {bb['upper'].iloc[-1]:>12,.0f}")
            print(f"  중간: {bb['middle'].iloc[-1]:>12,.0f}")
            print(f"  하단: {bb['lower'].iloc[-1]:>12,.0f}")
            bw = bb["bandwidth"].iloc[-1]
            pos = (current - bb["lower"].iloc[-1]) / (bb["upper"].iloc[-1] - bb["lower"].iloc[-1]) * 100 \
                if bb["upper"].iloc[-1] != bb["lower"].iloc[-1] else 50
            print(f"  %B:   {pos:>10.1f}%  (밴드폭: {bw:.1f}%)")

        # RSI
        rsi_val = data["rsi"].iloc[-1]
        if not np.isnan(rsi_val):
            print("\n─── RSI ───")
            zone = "과매수 ⚠" if rsi_val >= 70 else "과매도 ⚠" if rsi_val <= 30 else "중립"
            bar = "█" * int(rsi_val / 2) + "░" * (50 - int(rsi_val / 2))
            print(f"  RSI(14): {rsi_val:>6.1f}  [{bar}] {zone}")

        # 스토캐스틱
        stoch = data["stoch"]
        k_val = stoch["K"].iloc[-1]
        d_val = stoch["D"].iloc[-1]
        if not np.isnan(k_val):
            print("\n─── 스토캐스틱 ───")
            print(f"  %K: {k_val:>6.1f}   %D: {d_val:>6.1f}   "
                  f"{'골든크로스' if k_val > d_val else '데드크로스'}")

        # ATR
        atr_val = data["atr"].iloc[-1]
        if not np.isnan(atr_val):
            print("\n─── ATR / 변동성 ───")
            print(f"  ATR(14): {atr_val:>10,.0f}  (변동성 {atr_val/current*100:.2f}%)")

        # 종합 판단
        print("\n─── 종합 시그널 ───")
        signals = self._evaluate_signals(data)
        for s in signals:
            print(f"  {s}")

        print("=" * 78)
        return data

    def _print_candle_chart(self, close, high, low, opn, dates, width=70):
        """터미널 캔들 차트"""
        all_min = min(low)
        all_max = max(high)
        span = all_max - all_min if all_max != all_min else 1

        print(f"\n  가격 (고: {all_max:,.0f} / 저: {all_min:,.0f})")
        print(f"  {'':>10}", end="")

        chart_h = 15
        canvas = [[" "] * len(close) for _ in range(chart_h)]

        for i in range(len(close)):
            h_pos = int((high[i] - all_min) / span * (chart_h - 1))
            l_pos = int((low[i] - all_min) / span * (chart_h - 1))
            o_pos = int((opn[i] - all_min) / span * (chart_h - 1))
            c_pos = int((close[i] - all_min) / span * (chart_h - 1))

            body_top = max(o_pos, c_pos)
            body_bot = min(o_pos, c_pos)
            is_bull = close[i] >= opn[i]

            for row in range(chart_h):
                if body_bot <= row <= body_top:
                    canvas[row][i] = "█" if is_bull else "▒"
                elif l_pos <= row <= h_pos:
                    canvas[row][i] = "│"

        for row in reversed(range(chart_h)):
            price_at_row = all_min + (row / (chart_h - 1)) * span
            line = "".join(canvas[row])
            if row == chart_h - 1 or row == 0 or row == chart_h // 2:
                print(f"  {price_at_row:>9,.0f} │{line}")
            else:
                print(f"  {'':>9} │{line}")

        # 날짜 축
        print(f"  {'':>9} └{'─' * len(close)}")
        if len(dates) > 0:
            first = str(dates[0])[4:8] if len(str(dates[0])) >= 8 else ""
            last = str(dates[-1])[4:8] if len(str(dates[-1])) >= 8 else ""
            mid_idx = len(dates) // 2
            mid = str(dates[mid_idx])[4:8] if len(str(dates[mid_idx])) >= 8 else ""
            pad = len(dates) // 2 - 2
            print(f"  {'':>10}{first}{'':>{max(0, pad)}}{mid}{'':>{max(0, pad)}}{last}")

    def _print_volume_bar(self, volume, dates, width=70):
        """거래량 막대 그래프"""
        max_vol = max(volume) if max(volume) > 0 else 1
        print(f"\n  거래량 (최대: {max_vol:,.0f})")
        bar_h = 4
        for row in reversed(range(bar_h)):
            threshold = max_vol * (row + 1) / bar_h
            line = ""
            for v in volume:
                line += "█" if v >= threshold else " "
            if row == bar_h - 1:
                print(f"  {max_vol:>9,.0f} │{line}")
            else:
                print(f"  {'':>9} │{line}")
        print(f"  {'':>9} └{'─' * len(volume)}")

    def _print_histogram(self, values, width=60):
        """MACD 히스토그램"""
        max_abs = max(abs(v) for v in values if not np.isnan(v)) if len(values) > 0 else 1
        if max_abs == 0:
            max_abs = 1
        line = ""
        for v in values:
            if np.isnan(v):
                line += " "
            elif v > 0:
                line += "▲"
            elif v < 0:
                line += "▼"
            else:
                line += "─"
        print(f"  {line}")

    def _evaluate_signals(self, data: dict) -> list[str]:
        """기술적 지표 기반 종합 시그널"""
        signals = []
        close = data["close"].iloc[-1]

        # MA 정배열/역배열
        ma5 = data["ma5"].iloc[-1]
        ma20 = data["ma20"].iloc[-1]
        ma60 = data["ma60"].iloc[-1]
        if not any(np.isnan(v) for v in [ma5, ma20, ma60]):
            if ma5 > ma20 > ma60:
                signals.append("📈 이동평균 정배열 (강세)")
            elif ma5 < ma20 < ma60:
                signals.append("📉 이동평균 역배열 (약세)")
            else:
                signals.append("↔️  이동평균 혼조")

        # MACD
        macd_hist = data["macd"]["histogram"].iloc[-1]
        macd_prev = data["macd"]["histogram"].iloc[-2] if len(data["macd"]["histogram"]) > 1 else 0
        if not np.isnan(macd_hist):
            if macd_hist > 0 and macd_prev <= 0:
                signals.append("📈 MACD 매수 전환")
            elif macd_hist < 0 and macd_prev >= 0:
                signals.append("📉 MACD 매도 전환")
            elif macd_hist > 0:
                signals.append("📈 MACD 상승 지속")
            else:
                signals.append("📉 MACD 하락 지속")

        # RSI
        rsi_val = data["rsi"].iloc[-1]
        if not np.isnan(rsi_val):
            if rsi_val >= 70:
                signals.append(f"⚠️  RSI 과매수 ({rsi_val:.0f}) - 매도 주의")
            elif rsi_val <= 30:
                signals.append(f"⚠️  RSI 과매도 ({rsi_val:.0f}) - 반등 기대")
            else:
                signals.append(f"✅ RSI 중립 ({rsi_val:.0f})")

        # 볼린저 밴드 위치
        bb = data["bb"]
        upper = bb["upper"].iloc[-1]
        lower = bb["lower"].iloc[-1]
        if not np.isnan(upper):
            if close >= upper:
                signals.append("⚠️  볼린저 상단 돌파 - 과열 주의")
            elif close <= lower:
                signals.append("⚠️  볼린저 하단 이탈 - 반등 가능")
            else:
                signals.append("✅ 볼린저 밴드 내 정상 범위")

        # 매수/매도 카운트
        buy_cnt = sum(1 for s in signals if "매수" in s or "강세" in s or "반등" in s or "상승" in s)
        sell_cnt = sum(1 for s in signals if "매도" in s or "약세" in s or "과열" in s or "하락" in s or "과매수" in s)

        if buy_cnt > sell_cnt:
            signals.append(f"\n  ➡️  종합: 매수 우위 (매수 {buy_cnt} vs 매도 {sell_cnt})")
        elif sell_cnt > buy_cnt:
            signals.append(f"\n  ➡️  종합: 매도 우위 (매수 {buy_cnt} vs 매도 {sell_cnt})")
        else:
            signals.append(f"\n  ➡️  종합: 중립 (매수 {buy_cnt} vs 매도 {sell_cnt})")

        return signals
