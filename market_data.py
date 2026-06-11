"""
REST API 시세 조회 모듈

한국투자증권 REST API를 통해 현재가, 일봉/분봉, 호가 등 시세 데이터를 조회합니다.
"""

import logging
from datetime import datetime

import pandas as pd

from auth import KISAuth

logger = logging.getLogger(__name__)


class MarketData:
    """KIS REST API 기반 시세 조회 클래스"""

    def __init__(self, kis_auth: KISAuth):
        self._auth = kis_auth

    @property
    def _env_dv(self) -> str:
        return "demo" if self._auth.is_paper else "real"

    # ─── 현재가 시세 ─────────────────────────────────────

    def get_price(self, stock_code: str, market: str = "J") -> pd.DataFrame:
        """
        주식 현재가 시세 조회

        Args:
            stock_code: 종목코드 (예: "005930")
            market: J=KRX, NX=NXT, UN=통합
        """
        params = {
            "FID_COND_MRKT_DIV_CODE": market,
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            "FHKST01010100", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output, index=[0])
        logger.error("현재가 조회 실패 [%s]: %s", stock_code, res.error_message())
        return pd.DataFrame()

    # ─── 일별 시세 (일봉/주봉/월봉) ──────────────────────

    def get_daily_price(self, stock_code: str, period: str = "D",
                        adjusted: str = "1") -> pd.DataFrame:
        """
        일별/주별/월별 시세 조회

        Args:
            stock_code: 종목코드
            period: D=일, W=주, M=월
            adjusted: 0=수정주가 미반영, 1=수정주가 반영
        """
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
            "FID_INPUT_DATE_1": "20200101",
            "FID_INPUT_DATE_2": datetime.today().strftime("%Y%m%d"),
            "FID_PERIOD_DIV_CODE": period,
            "FID_ORG_ADJ_PRC": adjusted,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
            "FHKST03010100", "", params
        )
        if res.is_ok():
            df = pd.DataFrame(res.body.output2)
            if not df.empty:
                for col in ["stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol"]:
                    if col in df.columns:
                        df[col] = pd.to_numeric(df[col], errors="coerce")
                df = df.sort_values("stck_bsop_date").reset_index(drop=True)
            return df
        logger.error("일별시세 조회 실패 [%s]: %s", stock_code, res.error_message())
        return pd.DataFrame()

    # ─── 분봉 시세 ───────────────────────────────────────

    def get_minute_price(self, stock_code: str, time_unit: str = "1") -> pd.DataFrame:
        """
        당일 분봉 시세 조회

        Args:
            stock_code: 종목코드
            time_unit: 분 단위 (1, 3, 5, 10, 15, 30, 60)
        """
        now = datetime.now().strftime("%H%M%S")
        params = {
            "FID_ETC_CLS_CODE": "",
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
            "FID_INPUT_HOUR_1": now,
            "FID_PW_DATA_INCU_YN": "Y",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice",
            "FHKST03010200", "", params
        )
        if res.is_ok():
            df = pd.DataFrame(res.body.output2)
            if not df.empty:
                for col in ["stck_oprc", "stck_hgpr", "stck_lwpr", "stck_prpr", "cntg_vol"]:
                    if col in df.columns:
                        df[col] = pd.to_numeric(df[col], errors="coerce")
            return df
        logger.error("분봉 조회 실패 [%s]: %s", stock_code, res.error_message())
        return pd.DataFrame()

    # ─── 호가 조회 ───────────────────────────────────────

    def get_orderbook(self, stock_code: str) -> pd.DataFrame:
        """현재 호가(매수/매도 10호가) 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn",
            "FHKST01010200", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output1, index=[0]) if hasattr(res.body, "output1") else pd.DataFrame(res.body.output, index=[0])
        logger.error("호가 조회 실패 [%s]: %s", stock_code, res.error_message())
        return pd.DataFrame()

    # ─── 투자자별 매매동향 ────────────────────────────────

    def get_investor_trend(self, stock_code: str) -> pd.DataFrame:
        """투자자별 매매동향 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-investor",
            "FHKST01010900", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output)
        logger.error("투자자동향 조회 실패 [%s]: %s", stock_code, res.error_message())
        return pd.DataFrame()

    # ─── 거래량 순위 ─────────────────────────────────────

    def get_volume_rank(self) -> pd.DataFrame:
        """거래량 상위 종목 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_COND_SCR_DIV_CODE": "20171",
            "FID_INPUT_ISCD": "0000",
            "FID_DIV_CLS_CODE": "0",
            "FID_BLNG_CLS_CODE": "0",
            "FID_TRGT_CLS_CODE": "111111111",
            "FID_TRGT_EXLS_CLS_CODE": "000000",
            "FID_INPUT_PRICE_1": "0",
            "FID_INPUT_PRICE_2": "0",
            "FID_VOL_CNT": "0",
            "FID_INPUT_DATE_1": "",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/volume-rank",
            "FHPST01710000", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output)
        logger.error("거래량순위 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 복수 종목 현재가 일괄 조회 ──────────────────────

    def get_prices_batch(self, stock_codes: list[str]) -> dict[str, dict]:
        """여러 종목의 현재가를 한번에 조회하여 dict로 반환"""
        result = {}
        for code in stock_codes:
            df = self.get_price(code)
            if not df.empty:
                row = df.iloc[0]
                result[code] = {
                    "price": int(row.get("stck_prpr", 0)),
                    "change_rate": float(row.get("prdy_ctrt", 0)),
                    "volume": int(row.get("acml_vol", 0)),
                    "high": int(row.get("stck_hgpr", 0)),
                    "low": int(row.get("stck_lwpr", 0)),
                    "open": int(row.get("stck_oprc", 0)),
                }
            self._auth.smart_sleep()
        return result

    # ─── 시가총액 순위 ───────────────────────────────────

    def get_market_cap_rank(self) -> pd.DataFrame:
        """시가총액 상위 종목 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_COND_SCR_DIV_CODE": "20174",
            "FID_INPUT_ISCD": "0000",
            "FID_DIV_CLS_CODE": "0",
            "FID_TRGT_CLS_CODE": "0",
            "FID_TRGT_EXLS_CLS_CODE": "0",
            "FID_INPUT_PRICE_1": "0",
            "FID_INPUT_PRICE_2": "0",
            "FID_VOL_CNT": "0",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/ranking/market-cap",
            "FHPST01740000", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("시가총액순위 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 등락률 순위 ─────────────────────────────────────

    def get_fluctuation_rank(self, sort: str = "0") -> pd.DataFrame:
        """
        등락률 상위/하위 종목 조회

        Args:
            sort: 0=상승률순, 1=하락률순
        """
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_COND_SCR_DIV_CODE": "20170",
            "FID_INPUT_ISCD": "0000",
            "FID_RANK_SORT_CLS_CODE": sort,
            "FID_INPUT_CNT_1": "0",
            "FID_PRC_CLS_CODE": "0",
            "FID_INPUT_PRICE_1": "0",
            "FID_INPUT_PRICE_2": "0",
            "FID_VOL_CNT": "0",
            "FID_TRGT_CLS_CODE": "0",
            "FID_TRGT_EXLS_CLS_CODE": "0",
            "FID_DIV_CLS_CODE": "0",
            "FID_RSFL_RATE1": "",
            "FID_RSFL_RATE2": "",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/ranking/fluctuation",
            "FHPST01700000", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("등락률순위 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 신고가/신저가 근접 종목 ─────────────────────────

    def get_near_highlow(self, div_code: str = "0") -> pd.DataFrame:
        """
        52주 신고가/신저가 근접 종목

        Args:
            div_code: 0=신고가근접, 1=신저가근접
        """
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_COND_SCR_DIV_CODE": "20176",
            "FID_INPUT_ISCD": "0000",
            "FID_DIV_CLS_CODE": div_code,
            "FID_INPUT_CNT_1": "0",
            "FID_INPUT_CNT_2": "0",
            "FID_PRC_CLS_CODE": "0",
            "FID_TRGT_CLS_CODE": "0",
            "FID_TRGT_EXLS_CLS_CODE": "0",
            "FID_APLY_RANG_PRC_1": "0",
            "FID_APLY_RANG_PRC_2": "0",
            "FID_APLY_RANG_VOL": "0",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/ranking/near-new-highlow",
            "FHPST01760000", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("신고가/신저가 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 배당률 순위 ─────────────────────────────────────

    def get_dividend_rank(self) -> pd.DataFrame:
        """배당수익률 상위 종목 조회"""
        year = datetime.today().strftime("%Y")
        params = {
            "CTS_AREA": "",
            "GB1": "0",
            "UPJONG": "0001",
            "GB2": "0",
            "GB3": "0",
            "F_DT": f"{year}0101",
            "T_DT": f"{year}1231",
            "GB4": "0",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/ranking/dividend-rate",
            "FHKST130400C0", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("배당률순위 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 외국인/기관 순매수 종합 ──────────────────────────

    def get_foreign_institution_rank(self, div_code: str = "0") -> pd.DataFrame:
        """
        외국인/기관 순매수 상위 종목

        Args:
            div_code: 0=순매수, 1=순매도
        """
        params = {
            "FID_COND_MRKT_DIV_CODE": "V",
            "FID_COND_SCR_DIV_CODE": "16119",
            "FID_INPUT_ISCD": "0000",
            "FID_DIV_CLS_CODE": div_code,
            "FID_RANK_SORT_CLS_CODE": "0",
            "FID_ETC_CLS_CODE": "",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/foreign-institution-total",
            "FHKST130000C0", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("외국인기관 순매수 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 시장 종합 리포트 출력 ────────────────────────────

    def print_market_overview(self):
        """시장 종합 현황 출력"""
        print()
        print("=" * 78)
        print(f"  시장 종합 현황 ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
        print("=" * 78)

        # 거래량 상위
        vol_df = self.get_volume_rank()
        if not vol_df.empty:
            print("\n─── 거래량 TOP 10 ───")
            cols = [c for c in ["hts_kor_isnm", "stck_prpr", "prdy_vrss",
                                 "prdy_ctrt", "acml_vol", "acml_tr_pbmn"] if c in vol_df.columns]
            if cols:
                head = vol_df[cols].head(10).rename(columns={
                    "hts_kor_isnm": "종목명", "stck_prpr": "현재가",
                    "prdy_vrss": "전일비", "prdy_ctrt": "등락률(%)",
                    "acml_vol": "거래량", "acml_tr_pbmn": "거래대금",
                })
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 상승률 상위
        up_df = self.get_fluctuation_rank("0")
        if not up_df.empty:
            print("\n─── 상승률 TOP 10 ───")
            cols = [c for c in ["hts_kor_isnm", "stck_prpr", "prdy_vrss",
                                 "prdy_ctrt", "acml_vol"] if c in up_df.columns]
            if cols:
                head = up_df[cols].head(10).rename(columns={
                    "hts_kor_isnm": "종목명", "stck_prpr": "현재가",
                    "prdy_vrss": "전일비", "prdy_ctrt": "등락률(%)",
                    "acml_vol": "거래량",
                })
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 하락률 상위
        down_df = self.get_fluctuation_rank("1")
        if not down_df.empty:
            print("\n─── 하락률 TOP 10 ───")
            cols = [c for c in ["hts_kor_isnm", "stck_prpr", "prdy_vrss",
                                 "prdy_ctrt", "acml_vol"] if c in down_df.columns]
            if cols:
                head = down_df[cols].head(10).rename(columns={
                    "hts_kor_isnm": "종목명", "stck_prpr": "현재가",
                    "prdy_vrss": "전일비", "prdy_ctrt": "등락률(%)",
                    "acml_vol": "거래량",
                })
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 시가총액 상위
        cap_df = self.get_market_cap_rank()
        if not cap_df.empty:
            print("\n─── 시가총액 TOP 10 ───")
            cols = [c for c in ["hts_kor_isnm", "stck_prpr", "prdy_ctrt",
                                 "hts_avls", "acml_vol"] if c in cap_df.columns]
            if cols:
                head = cap_df[cols].head(10).rename(columns={
                    "hts_kor_isnm": "종목명", "stck_prpr": "현재가",
                    "prdy_ctrt": "등락률(%)", "hts_avls": "시가총액(억)",
                    "acml_vol": "거래량",
                })
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 외국인 순매수
        frg_df = self.get_foreign_institution_rank("0")
        if not frg_df.empty:
            print("\n─── 외국인/기관 순매수 TOP 10 ───")
            cols = [c for c in ["hts_kor_isnm", "stck_prpr", "prdy_ctrt",
                                 "frgn_ntby_qty", "orgn_ntby_qty"] if c in frg_df.columns]
            if cols:
                head = frg_df[cols].head(10).rename(columns={
                    "hts_kor_isnm": "종목명", "stck_prpr": "현재가",
                    "prdy_ctrt": "등락률(%)", "frgn_ntby_qty": "외국인순매수",
                    "orgn_ntby_qty": "기관순매수",
                })
                print(head.to_string(index=False))

        print("\n" + "=" * 78)
