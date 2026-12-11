import streamlit as st
import requests
import pandas as pd
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

st.set_page_config(page_title="CHANDAN SCANNER", layout="wide")

st.title("🚀 CHANDAN FUTURES SCANNER")
st.subheader("15 Minute Smart Signals")

st.warning("Experimental signals only. Profit is not guaranteed.")

@st.cache_data(ttl=300)
def get_coins():
    url = "https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments"
    r = requests.get(url, params={"margin_currency_short_name[]": "USDT"}, timeout=20)
    return r.json()

def scan_coin(pair):
    try:
        now = int(time.time())
        url = "https://public.coindcx.com/market_data/candlesticks"
        params = {
            "pair": pair,
            "from": now - 172800,
            "to": now,
            "resolution": "15",
            "pcode": "f"
        }

        r = requests.get(url, params=params, timeout=20)
        candles = r.json().get("data", [])

        if len(candles) < 30:
            return None

        df = pd.DataFrame(candles).sort_values("time")

        for col in ["close", "high", "low", "volume"]:
            df[col] = pd.to_numeric(df[col])

        # Ignore unfinished 15-minute candle
        df = df[df["time"] + 900000 <= now * 1000]

        if len(df) < 30:
            return None

        df["EMA9"] = df["close"].ewm(span=9, adjust=False).mean()
        df["EMA21"] = df["close"].ewm(span=21, adjust=False).mean()

        delta = df["close"].diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = -delta.clip(upper=0).rolling(14).mean()
        rs = gain / loss.replace(0, float("nan"))
        df["RSI"] = 100 - (100 / (1 + rs))

        last = df.iloc[-1]
        prev = df.iloc[-21:-1]

        avg_volume = prev["volume"].mean()

        if pd.isna(last["RSI"]) or avg_volume <= 0:
            return None

        volume_ok = last["volume"] > avg_volume * 1.5
        entry = float(last["close"])

        if (last["EMA9"] > last["EMA21"]
            and 55 < last["RSI"] < 70
            and volume_ok
            and entry > prev["high"].max()):
            signal = "LONG"

        elif (last["EMA9"] < last["EMA21"]
            and 30 < last["RSI"] < 45
            and volume_ok
            and entry < prev["low"].min()):
            signal = "SHORT"

        else:
            return None

        previous_close = df["close"].shift(1)

        tr = pd.concat([
            df["high"] - df["low"],
            (df["high"] - previous_close).abs(),
            (df["low"] - previous_close).abs()
        ], axis=1).max(axis=1)

        atr = float(tr.rolling(14).mean().iloc[-1])

        if pd.isna(atr) or atr <= 0:
            return None

        if signal == "LONG":
            sl = entry - atr * 1.5
            t1 = entry + atr * 2
            t2 = entry + atr * 3
        else:
            sl = entry + atr * 1.5
            t1 = entry - atr * 2
            t2 = entry - atr * 3

        return {
            "Coin": pair,
            "Signal": signal,
            "Entry": entry,
            "Stop Loss": sl,
            "Target 1": t1,
            "Target 2": t2
        }

    except Exception:
        return None

if st.button("🔄 SCAN ALL USDT COINS"):
    with st.spinner("Scanning futures coins... Please wait"):
        try:
            coins = get_coins()
            results = []

            progress = st.progress(0)
            status = st.empty()

            with ThreadPoolExecutor(max_workers=5) as pool:
                jobs = [pool.submit(scan_coin, coin) for coin in coins]

                for i, job in enumerate(as_completed(jobs)):
                    result = job.result()
                    if result:
                        results.append(result)

                    progress.progress((i + 1) / len(jobs))
                    status.write(f"Scanned {i + 1} / {len(jobs)} coins")

            st.session_state["signals"] = results

        except Exception as e:
            st.error(f"Scanner error: {e}")

if "signals" in st.session_state:
    results = st.session_state["signals"]

    st.success(f"Signals found: {len(results)}")

    if results:
        st.dataframe(
            pd.DataFrame(results),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("No signals right now. Try scanning again.")
