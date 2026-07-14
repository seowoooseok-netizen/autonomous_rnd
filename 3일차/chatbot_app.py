import json
import os
import ssl
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import certifi
import pytz
import streamlit as st
import yfinance as yf
from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful assistant. Use tools when needed. Answer in Korean."
)

CITY_TZ = {
    "서울": "Asia/Seoul",
    "seoul": "Asia/Seoul",
    "뉴욕": "America/New_York",
    "new york": "America/New_York",
    "도쿄": "Asia/Tokyo",
    "tokyo": "Asia/Tokyo",
    "런던": "Europe/London",
    "london": "Europe/London",
}

WMO_WEATHER = {
    0: "맑음",
    1: "대체로 맑음",
    2: "부분적으로 흐림",
    3: "흐림",
    45: "안개",
    48: "짙은 안개",
    51: "이슬비",
    53: "이슬비",
    55: "강한 이슬비",
    61: "약한 비",
    63: "비",
    65: "강한 비",
    71: "약한 눈",
    73: "눈",
    75: "강한 눈",
    80: "소나기",
    95: "뇌우",
}


def _secure_urlopen(url, timeout=10):
    """Windows SSL 인증서 저장소 오류 우회"""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile=certifi.where())
    return urlopen(url, timeout=timeout, context=ctx)


# --- Tool 함수 (3.4 Tool_Calling.ipynb) ---

def get_city_time_basic():
    """도시 현재 시간을 반환(기본 버전: 시간대 미반영)"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_city_time_tz(city: str) -> str:
    key = city.strip().lower()
    tz_name = CITY_TZ.get(key) or CITY_TZ.get(city.strip())
    if not tz_name:
        return json.dumps({"error": f"지원하지 않는 도시: {city}"}, ensure_ascii=False)

    now = datetime.now(pytz.timezone(tz_name)).strftime("%Y-%m-%d %H:%M:%S")
    return json.dumps(
        {"city": city, "timezone": tz_name, "current_time": now},
        ensure_ascii=False,
    )


def get_us_stock_price(ticker: str) -> str:
    symbol = ticker.strip().upper()
    try:
        stock = yf.Ticker(symbol)
        hist = stock.history(period="2d")
        if hist.empty:
            return json.dumps({"error": f"{symbol} 데이터가 없습니다."}, ensure_ascii=False)

        latest = hist.iloc[-1]
        return json.dumps(
            {
                "ticker": symbol,
                "open": round(float(latest["Open"]), 2),
                "close": round(float(latest["Close"]), 2),
                "currency": "USD",
                "source": "yfinance",
            },
            ensure_ascii=False,
        )
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


def get_current_weather(city: str) -> str:
    """Open-Meteo API로 도시 현재 날씨 조회 (API 키 불필요)"""
    try:
        geo_query = urlencode({"name": city, "count": 1, "language": "ko", "format": "json"})
        with _secure_urlopen(
            f"https://geocoding-api.open-meteo.com/v1/search?{geo_query}", timeout=10
        ) as resp:
            geo_data = json.loads(resp.read().decode())

        results = geo_data.get("results") or []
        if not results:
            return json.dumps({"error": f"도시를 찾을 수 없습니다: {city}"}, ensure_ascii=False)

        place = results[0]
        lat, lon = place["latitude"], place["longitude"]
        place_name = place.get("name", city)

        weather_query = urlencode(
            {
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                "timezone": "auto",
            }
        )
        with _secure_urlopen(
            f"https://api.open-meteo.com/v1/forecast?{weather_query}", timeout=10
        ) as resp:
            weather_data = json.loads(resp.read().decode())

        current = weather_data["current"]
        weather_code = int(current["weather_code"])
        return json.dumps(
            {
                "city": place_name,
                "temperature_c": current["temperature_2m"],
                "humidity_percent": current["relative_humidity_2m"],
                "wind_speed_kmh": current["wind_speed_10m"],
                "condition": WMO_WEATHER.get(weather_code, f"코드 {weather_code}"),
                "source": "open-meteo",
            },
            ensure_ascii=False,
        )
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_city_time_basic",
            "description": "현재 시간을 반환합니다.",
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_city_time_tz",
            "description": "도시의 시간대를 반영해 현재 시간을 반환합니다.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_us_stock_price",
            "description": "ticker를 입력으로 받아 미국 주식 정보를 알려줍니다.",
            "parameters": {
                "type": "object",
                "properties": {"ticker": {"type": "string"}},
                "required": ["ticker"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_weather",
            "description": "도시 이름을 받아 현재 날씨(기온, 습도, 풍속, 날씨 상태)를 반환합니다.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "get_city_time_basic": get_city_time_basic,
    "get_city_time_tz": get_city_time_tz,
    "get_us_stock_price": get_us_stock_price,
    "get_current_weather": get_current_weather,
}


def get_client():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        st.error(
            f"`.env` 파일에 `OPENAI_API_KEY`를 설정하세요.\n\n"
            f"경로: `{ROOT / '.env'}`"
        )
        st.stop()
    return OpenAI(api_key=api_key)


def run_tool_loop(client, messages, model, temperature):
    """Tool Calling 루프 — notebook의 run_agent_once 확장 (다중 tool 호출 지원)"""
    tool_log = []
    total_usage = None

    while True:
        response = client.chat.completions.create(
            model=model,
            temperature=temperature,
            messages=messages,
            tools=TOOLS,
        )
        total_usage = response.usage
        msg = response.choices[0].message

        if not msg.tool_calls:
            messages.append({"role": "assistant", "content": msg.content or ""})
            return msg.content or "", total_usage, tool_log, messages

        assistant_message = msg.model_dump(exclude_none=True)
        messages.append(assistant_message)

        for tool_call in msg.tool_calls:
            fn_name = tool_call.function.name
            fn_args = json.loads(tool_call.function.arguments or "{}")
            result = TOOL_FUNCTIONS[fn_name](**fn_args)
            tool_log.append((fn_name, fn_args, result))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": str(result),
                }
            )


def main():
    st.set_page_config(page_title="OpenAI Tool 챗봇", page_icon="💬", layout="centered")
    st.title("💬 OpenAI Tool 챗봇")
    st.caption("3.4 Tool Calling — 시간 · 주식 · 날씨 조회")

    with st.sidebar:
        st.header("설정")
        model = st.selectbox("model", ["gpt-4o-mini", "gpt-4o"], index=0)
        temperature = st.slider("temperature", min_value=0.0, max_value=1.0, value=0.1, step=0.1)
        system_prompt = st.text_area("system 프롬프트", value=DEFAULT_SYSTEM_PROMPT, height=120)

        st.divider()
        st.caption("사용 가능한 Tool")
        st.markdown(
            "- `get_city_time_basic` — 현재 시간\n"
            "- `get_city_time_tz` — 도시별 시간\n"
            "- `get_us_stock_price` — 미국 주식\n"
            "- `get_current_weather` — 현재 날씨"
        )

        if st.session_state.get("last_tool_log"):
            st.divider()
            st.caption("마지막 Tool 호출")
            for fn_name, fn_args, result in st.session_state.last_tool_log:
                st.write(f"`{fn_name}({fn_args})`")
                st.caption(str(result)[:120])

        if st.button("대화 초기화", use_container_width=True):
            st.session_state.display_messages = []
            st.session_state.api_messages = []
            st.session_state.last_usage = None
            st.session_state.last_tool_log = []
            st.rerun()

        if st.session_state.get("last_usage"):
            usage = st.session_state.last_usage
            st.divider()
            st.caption("마지막 호출 토큰 사용")
            st.write(
                f"총 {usage.total_tokens} "
                f"(prompt: {usage.prompt_tokens} / completion: {usage.completion_tokens})"
            )

    if "display_messages" not in st.session_state:
        st.session_state.display_messages = []
    if "api_messages" not in st.session_state:
        st.session_state.api_messages = []
    if "last_usage" not in st.session_state:
        st.session_state.last_usage = None
    if "last_tool_log" not in st.session_state:
        st.session_state.last_tool_log = []

    for message in st.session_state.display_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    if prompt := st.chat_input("메시지를 입력하세요 (예: 서울 날씨, AAPL 주가)"):
        user_message = {"role": "user", "content": prompt}
        st.session_state.display_messages.append(user_message)
        st.session_state.api_messages.append(user_message)

        with st.chat_message("user"):
            st.markdown(prompt)

        client = get_client()
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(st.session_state.api_messages)

        with st.chat_message("assistant"):
            with st.spinner("답변 생성 중..."):
                try:
                    answer, usage, tool_log, updated_messages = run_tool_loop(
                        client, messages, model, temperature
                    )
                    st.session_state.last_usage = usage
                    st.session_state.last_tool_log = tool_log

                    # tool 호출 과정을 api_messages에 반영 (중간 assistant/tool 메시지 포함)
                    st.session_state.api_messages = [
                        m for m in updated_messages if m["role"] != "system"
                    ]
                except Exception as e:
                    st.error(f"API 호출 오류: {e}")
                    st.session_state.display_messages.pop()
                    st.session_state.api_messages.pop()
                    st.stop()

            st.markdown(answer)

        st.session_state.display_messages.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
