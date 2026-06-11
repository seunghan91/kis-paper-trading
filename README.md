# kis-paper-trading

한국투자증권(KIS) Open API를 활용한 **HTS 수준의 종합 모의투자 트레이딩 시스템**입니다.

> ⚠️ **교육·모의투자 목적**의 프로젝트입니다. 기본 설정은 모의투자(`vps`) 모드이며,
> 실전 모드 사용과 그에 따른 결과는 전적으로 사용자 책임입니다. 투자 권유가 아닙니다.

## 아키텍처

```
trading/
├── main.py                     # CLI 진입점 (12개 모드)
├── auth.py                     # KIS API 인증 (REST 토큰 / WebSocket 접속키)
├── market_data.py              # 시세 조회 + 시장 랭킹 (시총/등락률/거래량/외인기관/배당)
├── realtime.py                 # WebSocket 실시간 데이터 수집 (체결가/호가/체결통보)
├── trading_engine.py           # 매매 엔진 (주문/취소/정정/잔고/손익/리스크)
├── chart.py                    # 기술적 분석 차트 (캔들/MA/MACD/BB/RSI/스토캐스틱/ATR/OBV)
├── stock_info.py               # 종목 펀더멘탈 분석 (재무제표/투자의견/PER/PBR/실적추정)
├── account.py                  # 계좌 관리 (예수금/호가창/체결내역/기간손익/매수가능)
├── strategies/                 # 매매 전략
│   ├── base.py                 # 전략 베이스 클래스
│   ├── ma_crossover.py         # 이동평균 교차 전략
│   ├── rsi_strategy.py         # RSI 과매도/과매수 전략
│   ├── volume_breakout.py      # 거래량 돌파 전략
│   ├── macd_strategy.py        # MACD 골든/데드크로스 전략
│   └── bollinger_strategy.py   # 볼린저 밴드 반전/스퀴즈 전략
├── config/
│   ├── settings.yaml           # 설정 파일 (API키/종목/전략)
│   └── settings.yaml.example   # 설정 파일 예시
├── logs/                       # 매매 기록 (자동 생성)
└── requirements.txt
```

## 12가지 실행 모드

```bash
# ── 시장 정보 ──
python main.py --mode watchlist                   # 관심종목 대시보드 + 기술적 지표 요약
python main.py --mode market                      # 시장 종합 현황 (거래량/상승률/하락률/시총/외인기관)
python main.py --mode chart --code 005930         # 삼성전자 기술적 분석 차트 (캔들/MA/MACD/BB/RSI)
python main.py --mode chart --code 005930 --period W  # 주봉 차트
python main.py --mode info --code 005930          # 삼성전자 펀더멘탈 분석 (재무/의견/PER/PBR)
python main.py --mode orderbook --code 005930     # 삼성전자 호가창 (10단계)

# ── 계좌/거래 ──
python main.py --mode account                     # 계좌 현황 (예수금/보유종목/평가손익)
python main.py --mode orders --days 7             # 7일간 주문/체결 내역
python main.py --mode pending                     # 미체결 주문 + 정정/취소 가능 주문
python main.py --mode profit --days 30            # 30일간 실현 손익

# ── 매매 ──
python main.py --mode scan                        # 전략 시그널 스캔 (매매 실행 X)
python main.py --mode auto                        # 자동매매 (전략 기반, 5분 주기)
python main.py --mode realtime                    # WebSocket 실시간 체결/호가 스트리밍
python main.py --mode report                      # 포트폴리오 리포트
```

## 기능 상세

### 기술적 분석 차트 (chart.py)
- **캔들 차트** - 터미널 기반 양봉/음봉 시각화
- **이동평균선** - MA5, MA20, MA60, MA120, EMA12, EMA26
- **MACD** - MACD선, 시그널선, 히스토그램 + 추세 전환 감지
- **볼린저 밴드** - 상/중/하단, %B 위치, 밴드폭
- **RSI** - 과매수/과매도 구간 시각화
- **스토캐스틱** - %K/%D 골든/데드크로스
- **ATR** - 변동성 측정
- **OBV** - 거래량 누적
- **종합 시그널** - 모든 지표 종합하여 매수/매도 판단

### 종목 분석 (stock_info.py)
- **PER/PBR/EPS/BPS** - 밸류에이션 지표
- **시가총액, 52주 최고/최저**
- **손익계산서** - 매출/영업이익/순이익 (연간/분기)
- **대차대조표** - 총자산/부채/자본
- **투자의견** - 증권사 컨센서스 + 목표가
- **실적 추정** - 향후 실적 전망
- **투자자별 매매동향** - 외국인/기관/개인

### 계좌 관리 (account.py)
- **잔고 조회** - 예수금, 보유종목, 평가손익, 수익률
- **호가창** - 매수/매도 10단계 호가 + 잔량 + 예상체결가
- **주문 체결 내역** - 기간별 조회, 매수/매도/전체 필터
- **기간 실현손익** - 종목별 실현 손익 합계
- **매수 가능 금액** - 종목별 최대 매수 가능 수량

### 매매 엔진 (trading_engine.py)
- **매수/매도 주문** - 지정가/시장가
- **주문 정정** - 가격/수량 변경
- **주문 취소** - 전량/일부 취소
- **미체결 조회** - 미체결 주문 목록
- **정정/취소 가능 주문 조회**
- **리스크 관리** - 종목비중/손절/총손실한도/최대보유수

### 시장 현황 (market_data.py)
- **거래량 TOP** 종목
- **상승률 / 하락률 TOP** 종목
- **시가총액 TOP** 종목
- **외국인/기관 순매수 TOP** 종목
- **52주 신고가/신저가 근접** 종목
- **배당수익률 TOP** 종목

### 매매 전략 (5가지)

| 전략 | 설명 | 매수 조건 | 매도 조건 |
|------|------|-----------|-----------|
| `moving_average_crossover` | 이동평균 교차 | 골든크로스 + 거래량 확인 | 데드크로스 |
| `rsi` | RSI | 30이하 반등 | 70이상 하락 |
| `volume_breakout` | 거래량 돌파 | 거래량 급증 + 가격 상승 | 트레일링 스탑 |
| `macd` | MACD | MACD 골든크로스 | MACD 데드크로스 |
| `bollinger` | 볼린저 밴드 | 하단 반등 / 스퀴즈 돌파 | 상단 복귀 / 중심선 이탈 |

## 시작하기

```bash
cd trading
pip install -r requirements.txt

# settings.yaml에 모의투자 API 키 입력 후:
python main.py --mode watchlist    # 먼저 관심종목부터 확인
```

## 레퍼런스
- KIS API 문서: https://apiportal.koreainvestment.com/
- KIS GitHub: https://github.com/koreainvestment/open-trading-api
