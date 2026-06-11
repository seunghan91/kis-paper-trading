from strategies.base import BaseStrategy, Signal, TradeSignal
from strategies.ma_crossover import MovingAverageCrossover
from strategies.rsi_strategy import RSIStrategy
from strategies.volume_breakout import VolumeBreakout
from strategies.macd_strategy import MACDStrategy
from strategies.bollinger_strategy import BollingerStrategy

STRATEGIES = {
    "moving_average_crossover": MovingAverageCrossover,
    "rsi": RSIStrategy,
    "volume_breakout": VolumeBreakout,
    "macd": MACDStrategy,
    "bollinger": BollingerStrategy,
}


def get_strategy(name: str, params: dict = None) -> BaseStrategy:
    cls = STRATEGIES.get(name)
    if cls is None:
        raise ValueError(f"지원하지 않는 전략: {name}. 사용 가능: {list(STRATEGIES.keys())}")
    return cls(params=params)
