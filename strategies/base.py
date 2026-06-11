"""
매매 전략 베이스 클래스

모든 전략은 이 클래스를 상속하여 generate_signal() 메서드를 구현해야 합니다.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

import pandas as pd


class Signal(Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


@dataclass
class TradeSignal:
    """매매 시그널"""
    signal: Signal
    stock_code: str
    stock_name: str
    price: int = 0
    quantity: int = 0
    reason: str = ""
    confidence: float = 0.0  # 0.0 ~ 1.0


class BaseStrategy(ABC):
    """매매 전략 베이스 클래스"""

    def __init__(self, name: str, params: dict = None):
        self.name = name
        self.params = params or {}

    @abstractmethod
    def generate_signal(
        self,
        stock_code: str,
        stock_name: str,
        current_price: int,
        daily_data: pd.DataFrame,
        position_qty: int = 0,
        cash: float = 0,
    ) -> TradeSignal:
        """
        매매 시그널 생성

        Args:
            stock_code: 종목코드
            stock_name: 종목명
            current_price: 현재가
            daily_data: 일봉 데이터 (stck_clpr, stck_oprc, stck_hgpr, stck_lwpr, acml_vol)
            position_qty: 현재 보유 수량
            cash: 가용 현금
        Returns:
            TradeSignal
        """
        ...

    def calculate_quantity(self, price: int, cash: float, pct: float = 0.2) -> int:
        """투자비중 기반 주문수량 계산"""
        if price <= 0:
            return 0
        invest_amount = cash * pct
        return int(invest_amount // price)
