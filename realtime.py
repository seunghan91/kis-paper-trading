"""
실시간 데이터 수집 모듈 (WebSocket)

한국투자증권 WebSocket API를 통해 실시간 체결가, 호가 데이터를 수신합니다.
수신된 데이터는 콜백 함수를 통해 매매 엔진에 전달됩니다.
"""

import asyncio
import json
import logging
from collections.abc import Callable


from auth import KISAuth

logger = logging.getLogger(__name__)


# ─── TR ID 매핑 ──────────────────────────────────────────

REALTIME_TR = {
    "체결가_KRX": "H0STCNT0",
    "호가_KRX": "H0STASP0",
    "체결통보": "H0STCNI0",    # 내 주문 체결통보 (tr_key = HTS ID)
    "체결가_NXT": "H0NXCNT0",
    "호가_NXT": "H0NXASP0",
}

CCNL_COLUMNS = [
    "MKSC_SHRN_ISCD", "STCK_CNTG_HOUR", "STCK_PRPR", "PRDY_VRSS_SIGN",
    "PRDY_VRSS", "PRDY_CTRT", "WGHN_AVRG_STCK_PRC", "STCK_OPRC",
    "STCK_HGPR", "STCK_LWPR", "ASKP1", "BIDP1", "CNTG_VOL",
    "ACML_VOL", "ACML_TR_PBMN", "SELN_CNTG_CSNU", "SHNU_CNTG_CSNU",
    "NTBY_CNTG_CSNU", "CTTR", "SELN_CNTG_SMTN", "SHNU_CNTG_SMTN",
    "CCLD_DVSN", "SHNU_RATE", "PRDY_VOL_VRSS_ACML_VOL_RATE",
    "OPRC_HOUR", "OPRC_VRSS_PRPR_SIGN", "OPRC_VRSS_PRPR",
    "HGPR_HOUR", "HGPR_VRSS_PRPR_SIGN", "HGPR_VRSS_PRPR",
    "LWPR_HOUR", "LWPR_VRSS_PRPR_SIGN", "LWPR_VRSS_PRPR",
    "BSOP_DATE", "NEW_MKOP_CLS_CODE", "TRHT_YN",
    "ASKP_RSQN1", "BIDP_RSQN1", "TOTAL_ASKP_RSQN", "TOTAL_BIDP_RSQN",
    "VOL_TNRT", "PRDY_SMNS_HOUR_ACML_VOL", "PRDY_SMNS_HOUR_ACML_VOL_RATE",
    "HOUR_CLS_CODE", "MRKT_TRTM_CLS_CODE", "VI_STND_PRC",
]

ASKING_PRICE_COLUMNS = [
    "MKSC_SHRN_ISCD", "BSOP_HOUR", "HOUR_CLS_CODE",
    "ASKP1", "ASKP2", "ASKP3", "ASKP4", "ASKP5",
    "ASKP6", "ASKP7", "ASKP8", "ASKP9", "ASKP10",
    "BIDP1", "BIDP2", "BIDP3", "BIDP4", "BIDP5",
    "BIDP6", "BIDP7", "BIDP8", "BIDP9", "BIDP10",
    "ASKP_RSQN1", "ASKP_RSQN2", "ASKP_RSQN3", "ASKP_RSQN4", "ASKP_RSQN5",
    "ASKP_RSQN6", "ASKP_RSQN7", "ASKP_RSQN8", "ASKP_RSQN9", "ASKP_RSQN10",
    "BIDP_RSQN1", "BIDP_RSQN2", "BIDP_RSQN3", "BIDP_RSQN4", "BIDP_RSQN5",
    "BIDP_RSQN6", "BIDP_RSQN7", "BIDP_RSQN8", "BIDP_RSQN9", "BIDP_RSQN10",
    "TOTAL_ASKP_RSQN", "TOTAL_BIDP_RSQN",
    "OVTM_TOTAL_ASKP_RSQN", "OVTM_TOTAL_BIDP_RSQN",
    "ANTC_CNPR", "ANTC_CNQN", "ANTC_VOL", "ANTC_CNTG_VRSS",
    "ANTC_CNTG_VRSS_SIGN", "ANTC_CNTG_PRDY_CTRT",
    "ACML_VOL", "TOTAL_ASKP_RSQN_ICDC", "TOTAL_BIDP_RSQN_ICDC",
    "OVTM_TOTAL_ASKP_ICDC", "OVTM_TOTAL_BIDP_ICDC", "STCK_DEAL_CLS_CODE",
]

CCNL_NOTICE_COLUMNS = [
    "CUST_ID", "ACNT_NO", "ODER_NO", "OODER_NO", "SELN_BYOV_CLS",
    "RCTF_CLS", "PDNO", "CNTG_QTY", "CNTG_UNPR", "STCK_CNTG_HOUR",
    "RFUS_YN", "CNTG_YN", "ACPT_YN", "BRNC_NO", "ODER_QTY",
    "ODER_UNPR", "MGCO_APTM_ODNO", "RVSE_CNCL_DVSN_CD",
    "ODER_KIND", "ODER_COND", "STCK_SHRN_ISCD", "CNTG_ISNM",
    "CRDT_CLS", "CRDT_LOAN_DATE", "CNTG_ISNM40", "ODER_PRC",
]


class RealtimeDataCollector:
    """WebSocket 기반 실시간 데이터 수집기"""

    def __init__(self, kis_auth: KISAuth):
        self._auth = kis_auth
        self._subscriptions: list[dict] = []
        self._data_map: dict = {}
        self._on_tick: Callable | None = None
        self._on_orderbook: Callable | None = None
        self._on_notice: Callable | None = None
        self._running = False

    def subscribe_tick(self, stock_codes: list[str]):
        """실시간 체결가 구독 (KRX)"""
        for code in stock_codes:
            msg = self._auth.ws_data_fetch("H0STCNT0", "1", {"tr_key": code})
            self._subscriptions.append(msg)
            self._data_map.setdefault("H0STCNT0", {
                "columns": CCNL_COLUMNS, "encrypt": None, "key": None, "iv": None
            })
        logger.info("체결가 구독 등록: %s", stock_codes)

    def subscribe_orderbook(self, stock_codes: list[str]):
        """실시간 호가 구독 (KRX)"""
        for code in stock_codes:
            msg = self._auth.ws_data_fetch("H0STASP0", "1", {"tr_key": code})
            self._subscriptions.append(msg)
            self._data_map.setdefault("H0STASP0", {
                "columns": ASKING_PRICE_COLUMNS, "encrypt": None, "key": None, "iv": None
            })
        logger.info("호가 구독 등록: %s", stock_codes)

    def subscribe_notice(self, hts_id: str):
        """체결통보 구독"""
        msg = self._auth.ws_data_fetch("H0STCNI0", "1", {"tr_key": hts_id})
        self._subscriptions.append(msg)
        self._data_map.setdefault("H0STCNI0", {
            "columns": CCNL_NOTICE_COLUMNS, "encrypt": None, "key": None, "iv": None
        })
        logger.info("체결통보 구독 등록: %s", hts_id)

    def on_tick(self, callback: Callable[[str, dict], None]):
        """체결가 수신 콜백 등록: callback(stock_code, tick_data)"""
        self._on_tick = callback

    def on_orderbook(self, callback: Callable[[str, dict], None]):
        """호가 수신 콜백 등록: callback(stock_code, orderbook_data)"""
        self._on_orderbook = callback

    def on_notice(self, callback: Callable[[dict], None]):
        """체결통보 수신 콜백 등록: callback(notice_data)"""
        self._on_notice = callback

    async def _process_message(self, raw: str):
        """수신 메시지 파싱 및 콜백 호출"""
        if raw[0] in ("0", "1"):
            parts = raw.split("|")
            if len(parts) < 4:
                return

            tr_id = parts[1]
            dm = self._data_map.get(tr_id)
            if dm is None:
                return

            data_str = parts[3]
            if dm.get("encrypt") == "Y" and dm["key"] and dm["iv"]:
                data_str = self._auth.aes_cbc_base64_dec(dm["key"], dm["iv"], data_str)

            columns = dm["columns"]
            for line in data_str.strip().split("\n"):
                fields = line.rstrip("^").split("^")
                row = dict(zip(columns, fields))
                stock_code = row.get("MKSC_SHRN_ISCD", "")

                if tr_id == "H0STCNT0" and self._on_tick:
                    self._on_tick(stock_code, row)
                elif tr_id == "H0STASP0" and self._on_orderbook:
                    self._on_orderbook(stock_code, row)
                elif tr_id == "H0STCNI0" and self._on_notice:
                    self._on_notice(row)
        else:
            rsp = json.loads(raw)
            tr_id = rsp["header"]["tr_id"]

            if tr_id == "PINGPONG":
                return raw  # 핑퐁 응답 필요

            encrypt = rsp["header"].get("encrypt")
            body = rsp.get("body", {})
            output = body.get("output", {})

            if tr_id in self._data_map:
                if encrypt:
                    self._data_map[tr_id]["encrypt"] = encrypt
                if output.get("key"):
                    self._data_map[tr_id]["key"] = output["key"]
                if output.get("iv"):
                    self._data_map[tr_id]["iv"] = output["iv"]

            is_ok = body.get("rt_cd") == "0"
            msg1 = body.get("msg1", "")
            logger.info("[WS 시스템] tr_id=%s ok=%s msg=%s", tr_id, is_ok, msg1)

        return None

    async def _run(self, max_retries: int = 5):
        url = self._auth.get_ws_url()
        retry = 0

        while retry < max_retries and self._running:
            try:
                async with __import__("websockets").connect(url) as ws:
                    for sub in self._subscriptions:
                        await ws.send(json.dumps(sub))
                        await asyncio.sleep(0.3)
                        logger.info("구독 전송: %s", sub["body"]["input"]["tr_id"])

                    async for raw in ws:
                        pong = await self._process_message(raw)
                        if pong is not None:
                            await ws.pong(pong)

            except Exception as e:
                retry += 1
                logger.warning("WebSocket 연결 오류 (retry %d/%d): %s", retry, max_retries, e)
                await asyncio.sleep(2 ** retry)

        logger.info("WebSocket 수집기 종료")

    def start(self, max_retries: int = 5):
        """실시간 데이터 수집 시작 (블로킹)"""
        self._running = True
        try:
            asyncio.run(self._run(max_retries))
        except KeyboardInterrupt:
            logger.info("사용자에 의해 실시간 수집 종료")
            self._running = False

    def stop(self):
        self._running = False
