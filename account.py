"""
계좌 현황 모듈

예수금, 보유잔고, 평가손익, 실현손익, 매수가능금액, 기간별 손익 등
HTS 계좌 관련 기능을 제공합니다.
"""

import logging
from datetime import datetime, timedelta

import pandas as pd

from auth import KISAuth

logger = logging.getLogger(__name__)


class AccountManager:
    """KIS API 기반 계좌 관리"""

    def __init__(self, kis_auth: KISAuth):
        self._auth = kis_auth

    @property
    def _acct(self) -> str:
        return self._auth.env.my_acct

    @property
    def _prod(self) -> str:
        return self._auth.env.my_prod

    # ─── 잔고 조회 ────────────────────────────────────────

    def get_balance(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        주식 잔고 조회 (보유종목 + 계좌 요약)

        Returns:
            (보유종목 DataFrame, 계좌요약 DataFrame)
        """
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "AFHR_FLPR_YN": "N",
            "OFL_YN": "",
            "INQR_DVSN": "02",
            "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N",
            "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-balance",
            "TTTC8434R", "", params
        )
        if res.is_ok():
            holdings = pd.DataFrame(res.body.output1 if hasattr(res.body, "output1") else [])
            summary = pd.DataFrame(res.body.output2 if hasattr(res.body, "output2") else [])
            return holdings, summary
        logger.error("잔고 조회 실패: %s", res.error_message())
        return pd.DataFrame(), pd.DataFrame()

    # ─── 매수 가능 금액/수량 조회 ─────────────────────────

    def get_buyable_amount(self, stock_code: str, price: int,
                           order_type: str = "00") -> dict:
        """
        종목별 매수 가능 금액/수량 조회

        Args:
            stock_code: 종목코드
            price: 주문단가
            order_type: 00=지정가, 01=시장가
        """
        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "PDNO": stock_code,
            "ORD_UNPR": str(price),
            "ORD_DVSN": order_type,
            "CMA_EVLU_AMT_ICLD_YN": "Y",
            "OVRS_ICLD_YN": "N",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-psbl-order",
            "TTTC8908R", "", params
        )
        if res.is_ok():
            out = res.body.output if hasattr(res.body, "output") else {}
            if isinstance(out, dict):
                return {
                    "cash_available": int(out.get("ord_psbl_cash", 0)),
                    "max_quantity": int(out.get("nrcvb_buy_qty", 0)),
                    "max_amount": int(out.get("nrcvb_buy_amt", 0)),
                }
        logger.error("매수가능 조회 실패 [%s]", stock_code)
        return {"cash_available": 0, "max_quantity": 0, "max_amount": 0}

    # ─── 주문 체결 내역 (기간 조회) ───────────────────────

    def get_order_history(self, start_date: str = "", end_date: str = "",
                          side: str = "00", status: str = "00") -> pd.DataFrame:
        """
        주문 체결 내역 조회

        Args:
            start_date: 조회시작일 (YYYYMMDD, 기본: 오늘)
            end_date: 조회종료일 (YYYYMMDD, 기본: 오늘)
            side: 00=전체, 01=매도, 02=매수
            status: 00=전체, 01=체결, 02=미체결
        """
        if not start_date:
            start_date = datetime.today().strftime("%Y%m%d")
        if not end_date:
            end_date = datetime.today().strftime("%Y%m%d")

        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "INQR_STRT_DT": start_date,
            "INQR_END_DT": end_date,
            "SLL_BUY_DVSN_CD": side,
            "PDNO": "",
            "CCLD_DVSN": status,
            "INQR_DVSN": "00",
            "INQR_DVSN_3": "00",
            "ORD_GNO_BRNO": "",
            "ODNO": "",
            "INQR_DVSN_1": "",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
            "EXCG_ID_DVSN_CD": "KRX",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-daily-ccld",
            "TTTC0081R", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output1 if hasattr(res.body, "output1") else [])
        logger.error("체결내역 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 기간 손익 분석 ───────────────────────────────────

    def get_period_profit(self, start_date: str = "", end_date: str = "") -> pd.DataFrame:
        """기간별 실현 손익 조회"""
        if not start_date:
            start_date = (datetime.today() - timedelta(days=30)).strftime("%Y%m%d")
        if not end_date:
            end_date = datetime.today().strftime("%Y%m%d")

        params = {
            "CANO": self._acct,
            "ACNT_PRDT_CD": self._prod,
            "INQR_STRT_DT": start_date,
            "INQR_END_DT": end_date,
            "SORT_DVSN": "00",
            "PDNO": "",
            "CCLD_DVSN": "00",
            "WCR_TP_DVSN_CD": "00",
            "CTX_AREA_FK200": "",
            "CTX_AREA_NK200": "",
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/trading/inquire-period-profit",
            "TTTC8715R", "", params
        )
        if res.is_ok():
            return pd.DataFrame(res.body.output1 if hasattr(res.body, "output1") else [])
        logger.error("기간손익 조회 실패: %s", res.error_message())
        return pd.DataFrame()

    # ─── 호가 조회 (10단계) ───────────────────────────────

    def get_orderbook(self, stock_code: str) -> dict:
        """10단계 호가 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = self._auth.url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn",
            "FHKST01010200", "", params
        )
        if res.is_ok():
            out1 = res.body.output1 if hasattr(res.body, "output1") else {}
            out2 = res.body.output2 if hasattr(res.body, "output2") else {}
            return {"orderbook": out1, "expected": out2}
        logger.error("호가 조회 실패 [%s]", stock_code)
        return {}

    # ─── 종합 계좌 리포트 출력 ────────────────────────────

    def print_account_report(self):
        """계좌 종합 리포트 출력"""
        holdings, summary = self.get_balance()

        print()
        print("=" * 78)
        print(f"  계좌 현황 리포트 ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
        print("=" * 78)

        # 계좌 요약
        if not summary.empty:
            s = summary.iloc[0] if len(summary) > 0 else {}
            print("\n─── 계좌 요약 ───")
            fields = [
                ("예수금총액", "dnca_tot_amt"),
                ("D+2예수금", "prvs_rcdl_excc_amt"),
                ("총평가금액", "tot_evlu_amt"),
                ("매입금액합계", "pchs_amt_smtl_amt"),
                ("평가손익합계", "evlu_pfls_smtl_amt"),
                ("총수익률(%)", "tot_evlu_pfls_rt"),
                ("추정자산", "asst_icdc_amt"),
            ]
            for label, key in fields:
                val = s.get(key, "")
                if val not in ("", None):
                    try:
                        num = float(val)
                        if "률" in label or "%" in label:
                            print(f"  {label:>14}: {num:>18.2f} %")
                        else:
                            print(f"  {label:>14}: {num:>18,.0f} 원")
                    except (ValueError, TypeError):
                        print(f"  {label:>14}: {val:>18}")

        # 보유 종목
        if not holdings.empty:
            # 보유수량 > 0인 것만
            if "hldg_qty" in holdings.columns:
                holdings["hldg_qty"] = pd.to_numeric(holdings["hldg_qty"], errors="coerce")
                holdings = holdings[holdings["hldg_qty"] > 0]

            print(f"\n─── 보유 종목 ({len(holdings)}건) ───")
            print(f"  {'종목명':>12} {'보유수량':>8} {'평균매입가':>12} {'현재가':>10} "
                  f"{'평가손익':>12} {'수익률':>8}")
            print("  " + "-" * 70)

            for _, r in holdings.iterrows():
                name = r.get("prdt_name", "")[:8]
                qty = int(float(r.get("hldg_qty", 0)))
                avg = float(r.get("pchs_avg_pric", 0))
                cur = float(r.get("prpr", 0))
                pl = float(r.get("evlu_pfls_amt", 0))
                rate = float(r.get("evlu_pfls_rt", 0))
                print(f"  {name:>12} {qty:>8,d} {avg:>12,.0f} {cur:>10,.0f} "
                      f"{pl:>12,.0f} {rate:>+7.2f}%")
        else:
            print("\n  보유 종목이 없습니다.")

        print("=" * 78)

    # ─── 호가창 출력 ──────────────────────────────────────

    def print_orderbook(self, stock_code: str, stock_name: str = ""):
        """10단계 호가창 터미널 출력"""
        data = self.get_orderbook(stock_code)
        if not data or not data.get("orderbook"):
            print(f"  {stock_code} 호가 데이터 없음")
            return

        ob = data["orderbook"]
        if isinstance(ob, list):
            ob = ob[0] if ob else {}

        exp = data.get("expected", {})
        if isinstance(exp, list):
            exp = exp[0] if exp else {}

        print()
        print("=" * 58)
        print(f"  호가창: {stock_name}({stock_code})")
        print("=" * 58)
        print(f"  {'매도잔량':>12} {'매도호가':>10}  {'매수호가':>10} {'매수잔량':>12}")
        print("  " + "-" * 50)

        for i in range(10, 0, -1):
            ask_p = ob.get(f"askp{i}", "")
            ask_q = ob.get(f"askp_rsqn{i}", "")
            try:
                ask_p_fmt = f"{int(ask_p):>10,}" if ask_p else f"{'':>10}"
                ask_q_fmt = f"{int(ask_q):>12,}" if ask_q else f"{'':>12}"
            except (ValueError, TypeError):
                ask_p_fmt = f"{ask_p:>10}"
                ask_q_fmt = f"{ask_q:>12}"
            print(f"  {ask_q_fmt} {ask_p_fmt}  {'':>10} {'':>12}")

        print("  " + "=" * 50)

        for i in range(1, 11):
            bid_p = ob.get(f"bidp{i}", "")
            bid_q = ob.get(f"bidp_rsqn{i}", "")
            try:
                bid_p_fmt = f"{int(bid_p):>10,}" if bid_p else f"{'':>10}"
                bid_q_fmt = f"{int(bid_q):>12,}" if bid_q else f"{'':>12}"
            except (ValueError, TypeError):
                bid_p_fmt = f"{bid_p:>10}"
                bid_q_fmt = f"{bid_q:>12}"
            print(f"  {'':>12} {'':>10}  {bid_p_fmt} {bid_q_fmt}")

        print("  " + "-" * 50)

        total_ask = ob.get("total_askp_rsqn", "?")
        total_bid = ob.get("total_bidp_rsqn", "?")
        try:
            print(f"  총매도잔량: {int(total_ask):>12,}    총매수잔량: {int(total_bid):>12,}")
        except (ValueError, TypeError):
            print(f"  총매도잔량: {total_ask}    총매수잔량: {total_bid}")

        # 예상체결가
        if exp:
            antc = exp.get("antc_cnpr", "")
            antc_vol = exp.get("antc_vol", "")
            if antc:
                print(f"\n  예상체결가: {antc}  예상체결량: {antc_vol}")

        print("=" * 58)

    # ─── 체결 내역 출력 ───────────────────────────────────

    def print_order_history(self, days: int = 1, side: str = "00", status: str = "00"):
        """체결 내역 출력"""
        end_date = datetime.today().strftime("%Y%m%d")
        start_date = (datetime.today() - timedelta(days=max(0, days - 1))).strftime("%Y%m%d")

        df = self.get_order_history(start_date, end_date, side, status)

        side_label = {"00": "전체", "01": "매도", "02": "매수"}.get(side, "전체")
        status_label = {"00": "전체", "01": "체결", "02": "미체결"}.get(status, "전체")

        print()
        print("=" * 78)
        print(f"  주문/체결 내역 ({start_date}~{end_date}, {side_label}/{status_label})")
        print("=" * 78)

        if df.empty:
            print("  해당 기간 내 주문 내역이 없습니다.")
            print("=" * 78)
            return

        display_cols = [c for c in [
            "ord_dt", "odno", "pdno", "prdt_name", "sll_buy_dvsn_cd_name",
            "ord_qty", "ord_unpr", "tot_ccld_qty", "avg_prvs",
            "ord_dvsn_name", "ccld_yn",
        ] if c in df.columns]

        if display_cols:
            renamed = df[display_cols].rename(columns={
                "ord_dt": "일자", "odno": "주문번호", "pdno": "종목코드",
                "prdt_name": "종목명", "sll_buy_dvsn_cd_name": "매매",
                "ord_qty": "주문수량", "ord_unpr": "주문가", "tot_ccld_qty": "체결수량",
                "avg_prvs": "체결가", "ord_dvsn_name": "주문유형", "ccld_yn": "체결여부",
            })
            print(renamed.to_string(index=False))
        else:
            print(df.head(20).to_string(index=False))

        print(f"\n  총 {len(df)}건")
        print("=" * 78)

    # ─── 기간 손익 출력 ───────────────────────────────────

    def print_period_profit(self, days: int = 30):
        """기간별 실현 손익 출력"""
        end_date = datetime.today().strftime("%Y%m%d")
        start_date = (datetime.today() - timedelta(days=days)).strftime("%Y%m%d")

        df = self.get_period_profit(start_date, end_date)

        print()
        print("=" * 78)
        print(f"  기간 실현손익 ({start_date}~{end_date})")
        print("=" * 78)

        if df.empty:
            print("  해당 기간 실현 손익 내역이 없습니다.")
            print("=" * 78)
            return

        display_cols = [c for c in [
            "pdno", "prdt_name", "sll_qty", "sll_amt", "pchs_amt",
            "rlzt_pfls", "rlzt_erng_rt",
        ] if c in df.columns]

        if display_cols:
            renamed = df[display_cols].rename(columns={
                "pdno": "종목코드", "prdt_name": "종목명",
                "sll_qty": "매도수량", "sll_amt": "매도금액",
                "pchs_amt": "매입금액", "rlzt_pfls": "실현손익",
                "rlzt_erng_rt": "수익률(%)",
            })
            print(renamed.to_string(index=False))

            try:
                total_pl = sum(float(v) for v in df["rlzt_pfls"] if v)
                print(f"\n  실현 손익 합계: {total_pl:>15,.0f} 원")
            except Exception:
                pass
        else:
            print(df.to_string(index=False))

        print("=" * 78)
