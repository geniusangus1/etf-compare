# App.py
import datetime
import streamlit as st
from etf_config import BENCHMARK_OPTIONS, format_label, get_categorized_etfs
from portfolio import render_portfolio_tab
from single_view import render_single_tab
from dca_retire import render_dca_retire_tab
from monte_carlo import render_monte_carlo_tab

st.set_page_config(page_title="多檔 ETF 報酬率與風險比較", page_icon="📈", layout="wide")
st.title("📈 多檔 ETF 區間報酬率與回撤比較")
st.caption("資料來源：Yahoo Finance（已啟用還原股價 auto_adjust 反映含息報酬）")

if "calc_results" not in st.session_state:
    st.session_state.calc_results = None

MARKET_CAP_ETFS, HIGH_DIV_ETFS, ACTIVE_ETFS = get_categorized_etfs()

st.markdown("**📌 快速勾選常用 ETF（可跨類別複選）**")
cat_col1, cat_col2, cat_col3 = st.columns(3)
with cat_col1:
    sel_market = st.multiselect("📈 市值型", options=MARKET_CAP_ETFS, default=MARKET_CAP_ETFS[:1], format_func=format_label)
with cat_col2:
    sel_div = st.multiselect("💰 高股息", options=HIGH_DIV_ETFS, default=HIGH_DIV_ETFS[:2], format_func=format_label)
with cat_col3:
    sel_active = st.multiselect("🎯 主動式", options=ACTIVE_ETFS, default=[], format_func=format_label)

in_col1, in_col2 = st.columns([3, 2])
with in_col1:
    custom_tickers_input = st.text_input("✍️ 手動輸入其他股號（半形逗號隔開）", placeholder="例如：2330.TW, VOO, QQQ")
with in_col2:
    bench_choice = st.selectbox("🏁 大盤基準線 (Benchmark)", options=list(BENCHMARK_OPTIONS.keys()), index=1)

today = datetime.date.today()
quick_range = st.radio(
    "⏱️ 快速選擇回測區間 / 歷史股災壓力測試",
    ["近半年", "近一年", "今年以來", "💥 2020 疫情股災", "💥 2022 升息空頭", "💥 2024/07 日圓股災", "自訂區間"],
    index=2,
    horizontal=True
)

# 預設起訖日期對應（股災區間設定為「股災前高點」起算至「完整修復回血期」，才能看到完整跌幅與解套天數）
crisis_presets = {
    "💥 2020 疫情股災": (datetime.date(2020, 1, 20), datetime.date(2020, 12, 31)),
    "💥 2022 升息空頭": (datetime.date(2022, 1, 3), datetime.date(2023, 12, 31)),
    "💥 2024/07 日圓股災": (datetime.date(2024, 7, 11), datetime.date(2024, 12, 31)),
}
range_days = {"近半年": 182, "近一年": 365}

if quick_range in crisis_presets:
    default_start, default_end = crisis_presets[quick_range]
elif quick_range in range_days:
    default_start, default_end = today - datetime.timedelta(days=range_days[quick_range]), today
else:
    default_start, default_end = datetime.date(today.year, 1, 1), today

col1, col2 = st.columns(2)
with col1:
    start_date = st.date_input("起始日期", value=default_start)
with col2:
    end_date = st.date_input("終止日期", value=default_end)


selected_tickers = sel_market + sel_div + sel_active
custom_tickers = [t.strip().upper() for t in custom_tickers_input.split(",") if t.strip()]
all_tickers = list(dict.fromkeys(selected_tickers + custom_tickers))
bench_ticker = BENCHMARK_OPTIONS[bench_choice]

tab1, tab2, tab3, tab4 = st.tabs(["📊 單檔 ETF 橫向比較", "⚖️ 投資組合權重試算", "💰 定期定額與退休提領", "🔮 未來機率模擬"])

with tab1:
    render_single_tab(all_tickers, start_date, end_date, bench_ticker, bench_choice)

with tab2:
    render_portfolio_tab(all_tickers, start_date, end_date, bench_ticker, bench_choice)

with tab3:
    render_dca_retire_tab(all_tickers, start_date, end_date)

with tab4:
    render_monte_carlo_tab(all_tickers)
