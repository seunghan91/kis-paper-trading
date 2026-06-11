"""
KIS Open API 인증 모듈

한국투자증권 API 인증(토큰 발급/관리)과 공통 HTTP/WebSocket 요청을 담당합니다.
reference/open-trading-api/examples_user/kis_auth.py 기반으로 재구성.
"""

import asyncio
import copy
import json
import logging
import os
import time
from base64 import b64decode
from collections import namedtuple
from collections.abc import Callable
from datetime import datetime
from io import StringIO
from pathlib import Path

import pandas as pd
import requests
import websockets
import yaml
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

logger = logging.getLogger(__name__)

_CONFIG_DIR = Path(__file__).parent / "config"
_TOKEN_DIR = Path.home() / "KIS" / "config"
_TOKEN_DIR.mkdir(parents=True, exist_ok=True)


def _load_config(path: Path | None = None) -> dict:
    cfg_path = path or (_CONFIG_DIR / "settings.yaml")
    with open(cfg_path, encoding="UTF-8") as f:
        return yaml.load(f, Loader=yaml.FullLoader)


class KISAuth:
    """KIS API 인증 및 공통 요청 래퍼 클래스"""

    def __init__(self, config_path: Path | None = None):
        self._cfg = _load_config(config_path)
        self._token: str = ""
        self._approval_key: str = ""
        self._is_paper: bool = True
        self._smart_sleep: float = 0.5
        self._debug: bool = False
        self._env = None

        self._base_headers = {
            "Content-Type": "application/json",
            "Accept": "text/plain",
            "charset": "UTF-8",
            "User-Agent": self._cfg.get("my_agent", ""),
        }
        self._base_headers_ws = {"content-type": "utf-8"}

        token_file = _TOKEN_DIR / f"KIS{datetime.today().strftime('%Y%m%d')}"
        if not token_file.exists():
            token_file.touch()
        self._token_file = token_file

    @property
    def env(self):
        return self._env

    @property
    def is_paper(self):
        return self._is_paper

    def _save_token(self, token: str, expired: str):
        valid_date = datetime.strptime(expired, "%Y-%m-%d %H:%M:%S")
        with open(self._token_file, "w", encoding="utf-8") as f:
            f.write(f"token: {token}\n")
            f.write(f"valid-date: {valid_date}\n")

    def _read_token(self) -> str | None:
        try:
            with open(self._token_file, encoding="UTF-8") as f:
                tkg = yaml.load(f, Loader=yaml.FullLoader)
            if tkg is None:
                return None
            exp_dt = datetime.strftime(tkg["valid-date"], "%Y-%m-%d %H:%M:%S")
            now_dt = datetime.today().strftime("%Y-%m-%d %H:%M:%S")
            return tkg["token"] if exp_dt > now_dt else None
        except Exception:
            return None

    def _setup_env(self, token: str, svr: str, product: str):
        cfg = {}
        if svr == "prod":
            cfg["my_app"] = self._cfg["my_app"]
            cfg["my_sec"] = self._cfg["my_sec"]
            self._is_paper = False
            self._smart_sleep = 0.05
        else:
            cfg["my_app"] = self._cfg["paper_app"]
            cfg["my_sec"] = self._cfg["paper_sec"]
            self._is_paper = True
            self._smart_sleep = 0.5

        acct_map = {
            ("prod", "01"): "my_acct_stock",
            ("prod", "03"): "my_acct_future",
            ("prod", "08"): "my_acct_future",
            ("vps", "01"): "my_paper_stock",
            ("vps", "03"): "my_paper_future",
        }
        acct_key = acct_map.get((svr, product), "my_acct_stock" if svr == "prod" else "my_paper_stock")
        cfg["my_acct"] = self._cfg[acct_key]
        cfg["my_prod"] = product
        cfg["my_htsid"] = self._cfg["my_htsid"]
        cfg["my_url"] = self._cfg[svr]
        cfg["my_token"] = token or ""
        cfg["my_url_ws"] = self._cfg["ops" if svr == "prod" else "vops"]

        KISEnv = namedtuple("KISEnv", [
            "my_app", "my_sec", "my_acct", "my_prod",
            "my_htsid", "my_token", "my_url", "my_url_ws"
        ])
        self._env = KISEnv(**cfg)

    def auth(self, svr: str = "vps", product: str = "01"):
        """REST API 접근토큰 발급 및 인증"""
        ak1 = "my_app" if svr == "prod" else "paper_app"
        ak2 = "my_sec" if svr == "prod" else "paper_sec"

        saved_token = self._read_token()
        if saved_token is None:
            url = f"{self._cfg[svr]}/oauth2/tokenP"
            body = {
                "grant_type": "client_credentials",
                "appkey": self._cfg[ak1],
                "appsecret": self._cfg[ak2],
            }
            res = requests.post(url, data=json.dumps(body), headers=copy.deepcopy(self._base_headers))
            if res.status_code == 200:
                data = res.json()
                my_token = data["access_token"]
                my_expired = data["access_token_token_expired"]
                self._save_token(my_token, my_expired)
            else:
                logger.error("토큰 발급 실패: %s", res.text)
                raise RuntimeError(f"인증 실패 (HTTP {res.status_code})")
        else:
            my_token = saved_token

        self._setup_env(my_token, svr, product)
        self._token = my_token
        self._base_headers["authorization"] = f"Bearer {my_token}"
        self._base_headers["appkey"] = self._env.my_app
        self._base_headers["appsecret"] = self._env.my_sec
        logger.info("REST 인증 완료 (mode=%s)", svr)

    def auth_ws(self, svr: str = "vps"):
        """WebSocket 접속키(approval_key) 발급"""
        ak1 = "my_app" if svr == "prod" else "paper_app"
        ak2 = "my_sec" if svr == "prod" else "paper_sec"

        url = f"{self._cfg[svr]}/oauth2/Approval"
        body = {
            "grant_type": "client_credentials",
            "appkey": self._cfg[ak1],
            "secretkey": self._cfg[ak2],
        }
        res = requests.post(url, data=json.dumps(body), headers=copy.deepcopy(self._base_headers))
        if res.status_code == 200:
            self._approval_key = res.json()["approval_key"]
            self._base_headers_ws["approval_key"] = self._approval_key
            logger.info("WebSocket 인증 완료")
        else:
            logger.error("WebSocket 인증 실패: %s", res.text)
            raise RuntimeError(f"WebSocket 인증 실패 (HTTP {res.status_code})")

    def smart_sleep(self):
        time.sleep(self._smart_sleep)

    # ─── REST API 호출 ────────────────────────────────────

    def _get_headers(self) -> dict:
        return copy.deepcopy(self._base_headers)

    def url_fetch(self, api_url: str, tr_id: str, tr_cont: str = "",
                  params: dict = None, post: bool = False) -> "APIResp":
        """REST API 범용 호출"""
        url = f"{self._env.my_url}{api_url}"
        headers = self._get_headers()

        real_tr_id = tr_id
        if tr_id[0] in ("T", "J", "C") and self._is_paper:
            real_tr_id = "V" + tr_id[1:]

        headers["tr_id"] = real_tr_id
        headers["custtype"] = "P"
        headers["tr_cont"] = tr_cont

        if post:
            res = requests.post(url, headers=headers, data=json.dumps(params or {}))
        else:
            res = requests.get(url, headers=headers, params=params or {})

        if res.status_code == 200:
            return APIResp(res)
        else:
            logger.error("API 호출 오류: %s %s", res.status_code, res.text)
            return APIRespError(res.status_code, res.text)

    # ─── WebSocket 데이터 요청 구성 ────────────────────────

    def ws_data_fetch(self, tr_id: str, tr_type: str, params: dict) -> dict:
        headers = copy.deepcopy(self._base_headers_ws)
        headers["tr_type"] = tr_type
        headers["custtype"] = "P"
        inp = {"tr_id": tr_id}
        inp.update(params)
        return {"header": headers, "body": {"input": inp}}

    def get_ws_url(self) -> str:
        return f"{self._env.my_url_ws}/tryitout"

    @staticmethod
    def aes_cbc_base64_dec(key: str, iv: str, cipher_text: str) -> str:
        cipher = AES.new(key.encode("utf-8"), AES.MODE_CBC, iv.encode("utf-8"))
        return bytes.decode(unpad(cipher.decrypt(b64decode(cipher_text)), AES.block_size))


class APIResp:
    """REST API 응답 래퍼"""

    def __init__(self, resp: requests.Response):
        self._resp = resp
        self._body = namedtuple("body", resp.json().keys())(**resp.json())

    @property
    def status_code(self):
        return self._resp.status_code

    @property
    def body(self):
        return self._body

    @property
    def header(self):
        fld = {k: v for k, v in self._resp.headers.items() if k.islower()}
        return namedtuple("header", fld.keys())(**fld)

    def is_ok(self) -> bool:
        try:
            return self._body.rt_cd == "0"
        except Exception:
            return False

    def error_message(self) -> str:
        try:
            return f"{self._body.msg_cd}: {self._body.msg1}"
        except Exception:
            return "Unknown error"


class APIRespError:
    """REST API 에러 응답"""

    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self._text = text

    def is_ok(self) -> bool:
        return False

    def error_message(self) -> str:
        return f"HTTP {self.status_code}: {self._text}"

    @property
    def body(self):
        class _Empty:
            def __getattr__(self, name):
                return None
        return _Empty()

    @property
    def header(self):
        class _Empty:
            tr_cont = ""
            def __getattr__(self, name):
                return ""
        return _Empty()
