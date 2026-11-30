# portfolio.py
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from etf_config import ROLLING_WINDOWS, format_label
from metrics import calc_period_metrics, calc_rolling_stats, fetch_full_history

def simulate_portfolio(df_prices: pd.DataFrame, weights: np.ndarray, rebalance: bool) -> pd.Series:
    if not rebalance:
        norm = df_prices / df_prices.iloc[0]
        return (norm * weights).sum(axis=1)

    # 每年第一個交易日依目標權重自動再平衡
    port_pieces = []
    current_capital = 1.0
    for _, group in df_prices.groupby(df_prices.index.year):
        norm_yr = group / group.iloc[0]
        yr_val = (norm_yr * weights).sum(axis=1) * current_capital
        current_capital = float(yr_val.iloc[-1])
        port_pieces.append(yr_val)
    return pd.concat(port_pieces)

def render_portfolio_tab(tickers: list, start_date, end_date, bench_ticker, bench_choice: str):
    st.subheader("⚖️ 自訂投資組合權重與再平衡試算")
    if len(tickers) < 2:
        st.info("💡 請在上方選單**至少勾選 2 檔 ETF**（例如 `0050` + `00713`），即可在此設定比例並試算混搭效果！")
        return

    st.caption("設定各檔 ETF 的資金配置比例（系統會自動依比例換算為 100% 權重）：")
    w_cols = st.columns(min(len(tickers), 4))
    raw_weights = []
    default_w = round(100 / len(tickers), 1)

    for idx, t in enumerate(tickers):
        with w_cols[idx % 4]:
            w = st.number_input(f"{format_label(t)} (%)", min_value=0.0, max_value=100.0, value=default_w, step=5.0, key=f"w_{t}")
            raw_weights.append(w)

    total_w = sum(raw_weights)
    rebalance_mode = st.radio("🔄 再平衡機制", ["每年底自動再平衡（賣高買低）", "買進後不調整（Buy & Hold）"], horizontal=True)

    if st.button("⚖️ 開始試算投資組合表現", type="primary", use_container_width=True):
        if total_w <= 0:
            st.warning("⚠️ 總權重必須大於 0%！")
            return

        weights = np.array(raw_weights) / total_w
        price_dict = {}
        for t in tickers:
            s = fetch_full_history(t)
            if not s.empty:
                price_dict[t] = s

        if len(price_dict) < 2:
            st.warning("⚠️ 有效歷史資料的 ETF 不足 2 檔，無法建立組合。")
            return

        # 對齊所有成分 ETF 的共同上市交易日（取交集）
        df_all = pd.DataFrame(price_dict).dropna()
        if len(df_all) < 10:
            st.warning("⚠️ 所選 ETF 的共同重疊交易日過少（可能有剛掛牌的新 ETF），請改選成立較久的標的。")
            return

        rebalance = rebalance_mode.startswith("每年")
        full_port_series = simulate_portfolio(df_all, weights, rebalance)

        # 篩選指定回測區間
        mask = (full_port_series.index.date >= start_date) & (full_port_series.index.date <= end_date)
        period_port = full_port_series.loc[mask]
        if len(period_port) < 2:
            st.warning("⚠️ 所選日期區間內有效交易日不足 2 天（請注意組合起算日受限於最晚上市的那檔 ETF）。")
            return

        # 計算組合與各成分股在「相同共同起算日」下的績效對比
        summary_rows = []
        roi_curves, dd_curves = {}, {}

        p_row, p_roi, p_dd = calc_period_metrics(period_port, "⭐ 我的投資組合")
        summary_rows.append(p_row)
        roi_curves["⭐ 我的投資組合"] = p_roi
        dd_curves["⭐ 我的投資組合"] = p_dd

        for t in df_all.columns:
            lbl = format_label(t)
            sub_s = df_all[t].loc[mask]
            row, r_s, d_s = calc_period_metrics(sub_s, lbl)
            summary_rows.append(row)
            roi_curves[lbl] = r_s
            dd_curves[lbl] = d_s

        if bench_ticker and bench_ticker not in df_all.columns:
            b_full = fetch_full_history(bench_ticker)
            b_sub = b_full.loc[(b_full.index.date >= period_port.index[0].date()) & (b_full.index.date <= end_date)]
            if len(b_sub) >= 2:
                b_lbl = f"🏁 {bench_choice}"
                b_row, b_roi, b_dd = calc_period_metrics(b_sub, b_lbl)
                summary_rows.append(b_row)
                roi_curves[b_lbl] = b_roi
                dd_curves[b_lbl] = b_dd

        st.divider()
        st.success(f"✅ 組合實際套用權重：{' ＋ '.join([f'{format_label(t)} {w*100:.1f}%' for t, w in zip(df_all.columns, weights)])}（共同起算日：{period_port.index[0].strftime('%Y-%m-%d')}）")
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

        # 繪製組合 vs 單買走勢圖
        df_roi_p = pd.DataFrame(roi_curves)
        df_dd_p = pd.DataFrame(dd_curves)
        df_roi_p.index = df_roi_p.index.strftime("%Y-%m-%d")
        df_dd_p.index = df_dd_p.index.strftime("%Y-%m-%d")

        for title, df_plot, y_lbl in [
            ("📊 投資組合 vs 單一 ETF 累積報酬走勢（%）", df_roi_p, "累積報酬率 (%)"),
            ("🌊 投資組合 vs 單一 ETF 回撤水下圖（%）", df_dd_p, "回撤幅度 (%)")
        ]:
            st.subheader(title)
            fig = go.Figure()
            for col in df_plot.columns:
                is_port = col.startswith("⭐")
                line_cfg = dict(width=3.5, color="#FF4B4B") if is_port else dict(width=2.0, dash="dot")
                fig.add_trace(go.Scatter(x=df_plot.index, y=df_plot[col], mode="lines", name=col, line=line_cfg, hovertemplate="%{y:+.2f}%"))
            fig.add_hline(y=0, line_width=1, line_dash="dash", line_color="gray", opacity=0.5)
            fig.update_layout(
                hovermode="x unified", xaxis=dict(title="", fixedrange=True), yaxis=dict(title=y_lbl, ticksuffix="%", fixedrange=True),
                legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0), margin=dict(l=10, r=10, t=20, b=10), height=460
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        # 組合的滾動勝率統計
        roll_curves_dummy = {k: {} for k in ROLLING_WINDOWS.keys()}
        port_roll = calc_rolling_stats(full_port_series, "⭐ 我的投資組合", roll_curves_dummy)
        st.subheader("🔄 投資組合歷史滾動報酬與勝率")
        st.dataframe(pd.DataFrame([port_roll]), use_container_width=True, hide_index=True)
        # 新增：相關係數熱力圖（檢驗成分走勢是否高度重疊）
                # 新增：相關係數熱力圖（手機寬度最佳化版）
        if len(df_all.columns) >= 2:
            st.divider()
            st.subheader("🧩 成分 ETF 漲跌相關係數熱力圖（檢驗真分散 vs. 偽分散）")
            st.caption("💡 越接近 **+1.00（深紅）** 代表齊漲齊跌、分散效果低；越低（偏藍/白）代表走勢越互補。點擊格子可看完整中文名稱。")

            period_prices = df_all.loc[mask]
            corr_matrix = period_prices.pct_change().dropna().corr()

            # 座標軸只放純股號（如 0050）節省手機寬度；完整中文名稱放進點擊提示框
            short_codes = [c.replace(".TW", "").replace(".TWO", "") for c in corr_matrix.columns]
            full_names = [format_label(c) for c in corr_matrix.columns]
            custom_hover = [[f"{y_n} vs {x_n}" for x_n in full_names] for y_n in full_names]

            n_items = len(short_codes)
            dynamic_font = 13 if n_items <= 4 else (11 if n_items <= 6 else 9)

            fig_corr = go.Figure(data=go.Heatmap(
                z=corr_matrix.values,
                x=short_codes,
                y=short_codes,
                customdata=custom_hover,
                colorscale="RdBu_r",
                zmin=-1, zmax=1,
                showscale=False,  # 隱藏右側色條，把寶貴寬度全留給格子
                xgap=2, ygap=2,   # 格子間加入分隔細縫，數字不再黏在一起
                text=np.round(corr_matrix.values, 2),
                texttemplate="%{text:.2f}",
                textfont={"size": dynamic_font},
                hovertemplate="%{customdata}<br>相關係數: %{z:.2f}<extra></extra>"
            ))
            fig_corr.update_layout(
                xaxis=dict(type="category", fixedrange=True, tickangle=0),
                yaxis=dict(type="category", fixedrange=True, autorange="reversed"),
                margin=dict(l=5, r=5, t=15, b=15),
                height=max(320, n_items * 55)
            )

            st.plotly_chart(fig_corr, use_container_width=True, config={"displayModeBar": False})


