# 고래 포지션 감시 텔레그램 봇

Coinglass API를 폴링해 5백만 달러(`$5m`) 이상의 고래 청산 이벤트를 텔레그램으로 알려주는 봇입니다. 필요한 경우 롱/숏 오픈 이벤트도 확장할 수 있는 구조로 만들어져 있습니다.

## 기능

- **고래 청산 감시**: `/futures/liquidation/order` 엔드포인트를 주기적으로 조회
- **롱/숏 방향 분류**: 청산 방향(`BUY`/`SELL`)으로 롱/숏 판단
- **PnL 첨부**: 청산/미실현 손익 금액을 메시지에 포함
- **중복 알림 방지**: 메모리 기반 `event_id` 중복 제거
- **확장 인터페이스**: 별도 고래 포지션(Private/Prime) 엔드포인트 연동 가능

## 프로젝트 구조

```
whale-watch-bot/
├── .venv/
├── src/
│   └── whalebot/
│       ├── __init__.py
│       ├── bot.py           # 메인 폴링 루프
│       ├── coinglass.py     # Coinglass API 클라이언트
│       ├── config.py        # 환경변수 설정
│       ├── models.py        # 이벤트 모델
│       └── telegram.py      # 텔레그램 발송/포맷
├── tests/
│   └── test_whalebot.py     # Mock 기반 테스트
├── .env.example
├── pyproject.toml
└── README.md
```

## 설치

```bash
cd /Users/spiegel/Developer/whale-watch-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# .env 파일을 편집해 실제 키 입력
```

## 환경변수

| 변수 | 설명 | 기본값 |
|------|------|--------|
| `COINGLASS_API_KEY` | Coinglass API 키 *(필수)* | - |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Father에서 받은 토큰 *(필수)* | - |
| `TELEGRAM_CHAT_ID` | 알림을 받을 채팅 ID *(필수)* | - |
| `MIN_NOTIONAL_USD` | 알림 최소 명목금액(USD) | `5_000_000` |
| `POLL_INTERVAL_SECONDS` | Coinglass 폴링 주기(초) | `60` |
| `LOOKBACK_SECONDS` | 한 번 폴링할 때 되돌아볼 시간(초) | `120` |
| `WHALE_POSITION_URL` | *(옵션)* Private whale-position 엔드포인트 | - |

## 실행

```bash
source .venv/bin/activate
python -m whalebot.bot
```

## 테스트

```bash
source .venv/bin/activate
pytest
```

## 중요: 롱/숏 오픈 이벤트에 대해

현재 Coinglass 공식 v4 API 문서에는 **고래 포지션 오픈(롱/숏 진입)** 엔드포인트가 공개되어 있지 않습니다. 이 봇은 공식 문서에 노출된 `liquidation/order`를 기반으로 청산 이벤트를 감지합니다.

만약 Coinglass Prime/Enterprise 계정이나 별도의 고래 포지션 API URL이 있다면 `WHALE_POSITION_URL`에 설정하면 `LONG_OPEN` / `SHORT_OPEN` 이벤트도 같이 처리합니다. 형식은 `src/whalebot/coinglass.py`의 `_parse_whale_position_row`를 참조하세요.

## 라이선스

MIT
