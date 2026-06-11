"""
종목 분석 모듈

재무제표(손익계산서, 대차대조표), 투자의견, PER/PBR/배당,
실적 추정, 외국인/기관 매매동향 등 종목 펀더멘탈 분석 기능을 제공합니다.
"""

import logging
from datetime import datetime, timedelta

import pandas as pd

from auth import KISAuth

logger = logging.getLogger(__name__)


class StockInfo:
    """종목 정보 및 펀더멘탈 분석"""

    def __init__(self, kis_auth: KISAuth):
        self._auth = kis_auth

    # ─── 종목 기본정보 (PER/PBR/EPS 등) ────────────────────

    def get_basic_info(self, stock_code: str) -> pd.DataFrame:
        """종목 기본정보 조회 (종목명, 업종, 상장일 등)"""
        params = {"PRDT_TYPE_CD": "300", "PDNO": stock_code}
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/search-stock-info",
            "CTPF1002R", "", params
        )
        if res.is_ok():
            output = res.body.output if hasattr(res.body, "output") else {}
            return pd.DataFrame([output]) if isinstance(output, dict) else pd.DataFrame(output)
        logger.error("기본정보 조회 실패 [%s]", stock_code)
        return pd.DataFrame()

    def get_price_detail(self, stock_code: str) -> pd.DataFrame:
        """현재가 상세 (PER/PBR/배당수익률/시가총액 등)"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-price-2",
            "FHKST01010100", "", params
        )
        if res.is_ok():
            output = res.body.output if hasattr(res.body, "output") else {}
            return pd.DataFrame([output]) if isinstance(output, dict) else pd.DataFrame(output)
        logger.error("상세시세 조회 실패 [%s]", stock_code)
        return pd.DataFrame()

    # ─── 재무제표 ─────────────────────────────────────────

    def get_income_statement(self, stock_code: str, div_code: str = "0") -> pd.DataFrame:
        """
        손익계산서 조회

        Args:
            stock_code: 종목코드
            div_code: 0=연간, 1=분기
        """
        params = {
            "FID_DIV_CLS_CODE": div_code,
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/finance/income-statement",
            "FHKST66430200", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("손익계산서 조회 실패 [%s]", stock_code)
        return pd.DataFrame()

    def get_balance_sheet(self, stock_code: str, div_code: str = "0") -> pd.DataFrame:
        """
        대차대조표 조회

        Args:
            stock_code: 종목코드
            div_code: 0=연간, 1=분기
        """
        params = {
            "FID_DIV_CLS_CODE": div_code,
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/finance/balance-sheet",
            "FHKST66430100", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("대차대조표 조회 실패 [%s]", stock_code)
        return pd.DataFrame()

    # ─── 투자의견 / 컨센서스 ──────────────────────────────

    def get_invest_opinion(self, stock_code: str, months: int = 6) -> pd.DataFrame:
        """투자의견(증권사 리포트 컨센서스) 조회"""
        end_dt = datetime.today().strftime("%Y%m%d")
        start_dt = (datetime.today() - timedelta(days=months * 30)).strftime("%Y%m%d")
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_COND_SCR_DIV_CODE": "16633",
            "FID_INPUT_ISCD": stock_code,
            "FID_INPUT_DATE_1": start_dt,
            "FID_INPUT_DATE_2": end_dt,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/invest-opinion",
            "FHKST663300C0", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("투자의견 조회 실패 [%s]", stock_code)
        return pd.DataFrame()

    # ─── 실적 추정 ────────────────────────────────────────

    def get_estimate_performance(self, stock_code: str) -> pd.DataFrame:
        """증권사 실적 추정치 조회"""
        params = {"SHT_CD": stock_code}
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/estimate-perform",
            "FHKST66430600", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("실적추정 조회 실패 [%s]", stock_code)
        return pd.DataFrame()

    # ─── 투자자별 매매동향 ────────────────────────────────

    def get_investor_trend(self, stock_code: str) -> pd.DataFrame:
        """투자자별(외국인/기관/개인) 매매동향 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-investor",
            "FHKST01010900", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output if hasattr(res.body, "output") else [])
        logger.error("투자자동향 조회 실패 [%s]", stock_code)
        return pd.DataFrame()

    # ─── 외국인/기관 순매수 종합 ──────────────────────────

    def get_foreign_institution(self, stock_code: str = "0000",
                                 div_code: str = "0") -> pd.DataFrame:
        """
        외국인/기관 매매종합

        Args:
            stock_code: 종목코드 (0000=전체)
            div_code: 0=순매수상위, 1=순매도상위
        """
        params = {
            "FID_COND_MRKT_DIV_CODE": "V",
            "FID_COND_SCR_DIV_CODE": "16119",
            "FID_INPUT_ISCD": stock_code,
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
        logger.error("외국인기관 매매 조회 실패")
        return pd.DataFrame()

    # ─── 종합 리포트 출력 ─────────────────────────────────

    def print_analysis(self, stock_code: str, stock_name: str = ""):
        """종목 종합 분석 리포트 출력"""
        print()
        print("=" * 78)
        print(f"  종목 분석: {stock_name}({stock_code})")
        print("=" * 78)

        # 기본 시세 + PER/PBR
        price_df = self.get_price_detail(stock_code)
        if not price_df.empty:
            r = price_df.iloc[0]
            print("\n─── 시세 요약 ───")
            fields = [
                ("현재가", "stck_prpr"), ("전일대비", "prdy_vrss"),
                ("등락률(%)", "prdy_ctrt"), ("시가", "stck_oprc"),
                ("고가", "stck_hgpr"), ("저가", "stck_lwpr"),
                ("거래량", "acml_vol"), ("거래대금", "acml_tr_pbmn"),
                ("52주최고", "stck_dryy_hgpr"), ("52주최저", "stck_dryy_lwpr"),
                ("PER", "per"), ("PBR", "pbr"),
                ("EPS", "eps"), ("BPS", "bps"),
                ("배당수익률", "divi_rate"),
                ("시가총액(억)", "hts_avls"),
            ]
            for label, key in fields:
                val = r.get(key, "")
                if val not in ("", None):
                    try:
                        num = float(val)
                        if label in ("PER", "PBR", "등락률(%)", "배당수익률"):
                            print(f"  {label:>14}: {num:>15.2f}")
                        else:
                            print(f"  {label:>14}: {num:>15,.0f}")
                    except (ValueError, TypeError):
                        print(f"  {label:>14}: {val:>15}")
        self._auth.smart_sleep()

        # 투자자별 매매동향
        inv_df = self.get_investor_trend(stock_code)
        if not inv_df.empty:
            print("\n─── 투자자별 매매동향 (최근) ───")
            display_cols = [c for c in [
                "stck_bsop_date", "prsn_ntby_qty", "frgn_ntby_qty",
                "orgn_ntby_qty", "prsn_ntby_tr_pbmn", "frgn_ntby_tr_pbmn",
            ] if c in inv_df.columns]
            if display_cols:
                head = inv_df[display_cols].head(5)
                col_names = {
                    "stck_bsop_date": "일자", "prsn_ntby_qty": "개인(주)",
                    "frgn_ntby_qty": "외국인(주)", "orgn_ntby_qty": "기관(주)",
                    "prsn_ntby_tr_pbmn": "개인(억)", "frgn_ntby_tr_pbmn": "외국인(억)",
                }
                head = head.rename(columns=col_names)
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 투자의견
        opinion_df = self.get_invest_opinion(stock_code, months=3)
        if not opinion_df.empty:
            print("\n─── 투자의견 (최근 3개월) ───")
            display_cols = [c for c in [
                "stck_bsop_date", "invt_opnn", "rgbf_invt_opnn",
                "mbcr_name", "stck_prpr", "invt_opnn_cls_code",
            ] if c in opinion_df.columns]
            if display_cols:
                head = opinion_df[display_cols].head(10)
                col_names = {
                    "stck_bsop_date": "일자", "invt_opnn": "투자의견",
                    "rgbf_invt_opnn": "목표가", "mbcr_name": "증권사",
                    "stck_prpr": "현재가",
                }
                head = head.rename(columns={k: v for k, v in col_names.items() if k in head.columns})
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 손익계산서 (연간)
        is_df = self.get_income_statement(stock_code, "0")
        if not is_df.empty:
            print("\n─── 손익계산서 (연간) ───")
            display_cols = [c for c in [
                "stac_yymm", "sale_account", "sale_cost", "sale_totl_prfi",
                "bsop_prti", "thtr_ntin",
            ] if c in is_df.columns]
            if display_cols:
                head = is_df[display_cols].head(5)
                col_names = {
                    "stac_yymm": "결산월", "sale_account": "매출액",
                    "sale_cost": "매출원가", "sale_totl_prfi": "매출총이익",
                    "bsop_prti": "영업이익", "thtr_ntin": "당기순이익",
                }
                head = head.rename(columns={k: v for k, v in col_names.items() if k in head.columns})
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 대차대조표 (연간)
        bs_df = self.get_balance_sheet(stock_code, "0")
        if not bs_df.empty:
            print("\n─── 대차대조표 (연간) ───")
            display_cols = [c for c in [
                "stac_yymm", "total_aset", "total_lblt", "total_cptl",
                "cpfn",
            ] if c in bs_df.columns]
            if display_cols:
                head = bs_df[display_cols].head(5)
                col_names = {
                    "stac_yymm": "결산월", "total_aset": "총자산",
                    "total_lblt": "총부채", "total_cptl": "총자본",
                    "cpfn": "자본금",
                }
                head = head.rename(columns={k: v for k, v in col_names.items() if k in head.columns})
                print(head.to_string(index=False))
        self._auth.smart_sleep()

        # 실적 추정
        est_df = self.get_estimate_performance(stock_code)
        if not est_df.empty:
            print("\n─── 실적 추정 (컨센서스) ───")
            print(est_df.head(8).to_string(index=False))

        print("\n" + "=" * 78)
