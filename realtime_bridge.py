"""
실시간 데이터 브릿지 (Python WebSocket → Rails ActionCable)

KIS WebSocket에서 수신한 실시간 시세 데이터를 Rails 웹앱으로 전달합니다.
HTTP POST 방식으로 Rails API 엔드포인트에 전송하면
Rails가 ActionCable을 통해 프론트엔드로 브로드캐스트합니다.
"""

import json
import logging
import threading
import time
from collections.abc import Callable
from queue import Queue, Empty

import requests

from auth import KISAuth
from realtime import RealtimeDataCollector

logger = logging.getLogger(__name__)

DEFAULT_RAILS_URL = "http://localhost:3100"
BATCH_INTERVAL = 0.1
MAX_BATCH_SIZE = 50


class RealtimeBridge:
    """KIS 실시간 시세 → Rails ActionCable 브릿지"""

    def __init__(self, kis_auth: KISAuth, rails_url: str = DEFAULT_RAILS_URL,
                 api_token: str = "kis_bridge_internal"):
        self._auth = kis_auth
        self._rails_url = rails_url.rstrip("/")
        self._api_token = api_token
        self._collector = RealtimeDataCollector(kis_auth)
        self._tick_queue: Queue = Queue()
        self._orderbook_queue: Queue = Queue()
        self._running = False
        self._stats = {"ticks": 0, "orderbooks": 0, "errors": 0}

    @property
    def stats(self) -> dict:
        return self._stats.copy()

    def _post_to_rails(self, endpoint: str, payload: dict):
        url = f"{self._rails_url}{endpoint}"
        headers = {
            "Content-Type": "application/json",
            "X-Bridge-Token": self._api_token,
        }
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=2)
            if resp.status_code != 200:
                logger.warning("Rails POST failed: %s %s", resp.status_code, resp.text[:200])
                self._stats["errors"] += 1
        except requests.RequestException as e:
            logger.debug("Rails unreachable: %s", e)
            self._stats["errors"] += 1

    def _on_tick(self, code: str, data):
        try:
            payload = {
                "stock_code": code,
                "price": int(data.get("STCK_PRPR", 0)),
                "change_sign": str(data.get("PRDY_VRSS_SIGN", "3")),
                "change_amount": int(data.get("PRDY_VRSS", 0)),
                "change_rate": float(data.get("PRDY_CTRT", 0)),
                "volume": int(data.get("CNTG_VOL", 0)),
                "acc_volume": int(data.get("ACML_VOL", 0)),
                "acc_amount": int(data.get("ACML_TR_PBMN", 0)),
                "open_price": int(data.get("STCK_OPRC", 0)),
                "high_price": int(data.get("STCK_HGPR", 0)),
                "low_price": int(data.get("STCK_LWPR", 0)),
                "ask1": int(data.get("ASKP1", 0)),
                "bid1": int(data.get("BIDP1", 0)),
                "strength": float(data.get("CTTR", 0)),
                "trade_type": str(data.get("CCLD_DVSN", "")),
                "timestamp": str(data.get("STCK_CNTG_HOUR", "")),
            }
            self._tick_queue.put(payload)
            self._stats["ticks"] += 1

            sign = "+" if payload["change_amount"] >= 0 else ""
            logger.info(
                "[체결] %s | %s원 | %s%s (%s%s%%) | 거래량: %s",
                code, f'{payload["price"]:,}',
                sign, f'{payload["change_amount"]:,}',
                sign, f'{payload["change_rate"]:.2f}',
                f'{payload["volume"]:,}',
            )
        except (ValueError, TypeError) as e:
            logger.warning("체결 데이터 파싱 오류 (%s): %s", code, e)

    def _on_orderbook(self, code: str, data):
        try:
            asks = []
            bids = []
            for i in range(1, 11):
                asks.append({
                    "price": int(data.get(f"ASKP{i}", 0)),
                    "quantity": int(data.get(f"ASKP_RSQN{i}", 0)),
                })
                bids.append({
                    "price": int(data.get(f"BIDP{i}", 0)),
                    "quantity": int(data.get(f"BIDP_RSQN{i}", 0)),
                })

            payload = {
                "stock_code": code,
                "asks": asks,
                "bids": bids,
                "total_ask_qty": int(data.get("TOTAL_ASKP_RSQN", 0)),
                "total_bid_qty": int(data.get("TOTAL_BIDP_RSQN", 0)),
                "expected_price": int(data.get("ANTC_CNPR", 0)),
                "timestamp": str(data.get("BSOP_HOUR", "")),
            }
            self._orderbook_queue.put(payload)
            self._stats["orderbooks"] += 1
        except (ValueError, TypeError) as e:
            logger.warning("호가 데이터 파싱 오류 (%s): %s", code, e)

    def _on_notice(self, data):
        stock = data.get("STCK_SHRN_ISCD", data.get("PDNO", "?"))
        side = "매수" if data.get("SELN_BYOV_CLS") == "02" else "매도"
        logger.info(
            "[체결통보] %s %s %s주 @ %s원",
            stock, side, data.get("CNTG_QTY", "?"), data.get("CNTG_UNPR", "?"),
        )

    def _flush_loop(self):
        """큐에 쌓인 데이터를 주기적으로 Rails로 전송"""
        while self._running:
            ticks = []
            while len(ticks) < MAX_BATCH_SIZE:
                try:
                    ticks.append(self._tick_queue.get_nowait())
                except Empty:
                    break

            if ticks:
                self._post_to_rails("/api/v1/realtime/ticks", {"ticks": ticks})

            orderbooks = []
            while len(orderbooks) < MAX_BATCH_SIZE:
                try:
                    orderbooks.append(self._orderbook_queue.get_nowait())
                except Empty:
                    break

            if orderbooks:
                self._post_to_rails("/api/v1/realtime/orderbooks", {"orderbooks": orderbooks})

            time.sleep(BATCH_INTERVAL)

    def start(self, stock_codes: list[str], subscribe_orderbook: bool = True,
              hts_id: str | None = None):
        """브릿지 시작: KIS WebSocket 수신 + Rails 전달"""
        self._running = True

        self._collector.subscribe_tick(stock_codes)
        if subscribe_orderbook:
            self._collector.subscribe_orderbook(stock_codes)
        if hts_id:
            self._collector.subscribe_notice(hts_id)

        self._collector.on_tick(self._on_tick)
        self._collector.on_orderbook(self._on_orderbook)
        self._collector.on_notice(self._on_notice)

        flush_thread = threading.Thread(target=self._flush_loop, daemon=True)
        flush_thread.start()

        logger.info(
            "브릿지 시작: 종목=%s, 호가=%s, Rails=%s",
            stock_codes, subscribe_orderbook, self._rails_url,
        )
        self._collector.start()

    def stop(self):
        self._running = False
        self._collector.stop()
        logger.info("브릿지 종료. 통계: %s", self._stats)
