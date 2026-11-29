# monte_carlo.py
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from etf_config import format_label
from metrics import fetch_full_history

def render_monte_carlo_tab(tickers: list):
    st.subheader("🔮 蒙地卡羅未來資產機率模擬（Monte Carlo）")
    st.caption("💡 根據所選 ETF 的歷史年化報酬與波動度，隨機生成 500 種未來平行宇宙走勢，推演樂觀、中性與悲觀情境。")

    if not tickers:
        st.info("💡 請先在上方選單**勾選至少 1 檔 ETF**（例如 `0050` 或 `00713`），即可進行未來推演！")
        return

    c1, c2, c3 = st.columns(3)
    with c1:
        selected_t = st.selectbox("🎯 選擇要推演的標的", options=tickers, format_func=format_label)
    with c2:
        sim_years = st.slider("⏳ 推演未來年數", min_value=3, max_value=20, value=10, step=1)
    with c3:
        initial_cap = st.number_input("💵 期初投入本金（元）", min_value=10000, max_value=100000000, value=1000000, step=100000)

    monthly_add = st.number_input("➕ 每月定期定額加碼（元，若單筆投入請填 0）", min_value=0, max_value=1000000, value=10000, step=5000)

    if st.button("🎲 開始 500 次平行宇宙模擬", type="primary", use_container_width=True):
        lbl = format_label(selected_t)
        full_s = fetch_full_history(selected_t)
        if len(full_s) < 60:
            st.warning(f"⚠️ **{lbl}** 歷史交易日過少（未滿 3 個月），波動度樣本不足以進行長期推演。")
            return

        # 計算歷史日報酬率的平均數 (mu) 與標準差 (sigma)
        daily_ret = full_s.pct_change().dropna()
        mu_daily = float(daily_ret.mean())
        sigma_daily = float(daily_ret.std())

        ann_ret_est = mu_daily * 252 * 100
        ann_vol_est = sigma_daily * np.sqrt(252) * 100

        # 蒙地卡羅向量化模擬（500 條路徑 x 每年 252 個交易日）
        n_sims = 500
        n_days = sim_years * 252
        np.random.seed(42)  # 固定隨機種子讓同一設定結果穩定可重現

        # 幾何布朗運動 (GBM) 日報酬率矩陣
        drift = mu_daily - 0.5 * (sigma_daily ** 2)
        shocks = sigma_daily * np.random.normal(0, 1, size=(n_days, n_sims))
        daily_growth = np.exp(drift + shocks)

        # 逐月推進模擬資產累積（每月約 21 個交易日投入一次定期定額）
                paths = np.full((n_days + 1, n_sims), float(initial_cap))

        total_invested = initial_cap

        for d in range(1, n_days + 1):
            paths[d] = paths[d - 1] * daily_growth[d - 1]
            if monthly_add > 0 and d % 21 == 0:
                paths[d] += monthly_add
                total_invested += monthly_add

        # 計算各時間點的百分位數 (10% 悲觀, 50% 中位數, 90% 樂觀)
        p10 = np.percentile(paths, 10, axis=1)
        p50 = np.percentile(paths, 50, axis=1)
        p90 = np.percentile(paths, 90, axis=1)
        years_axis = np.linspace(0, sim_years, n_days + 1)

        st.divider()
        st.caption(f"📊 基準參數（取自 **{lbl}** 完整歷史）：年化預期報酬 **{ann_ret_est:.1f}%** ｜ 年化波動度 **{ann_vol_est:.1f}%** ｜ 累積總投入本金 **{int(total_invested):,} 元**")

        m1, m2, m3 = st.columns(3)
        m1.metric("🌧️ 悲觀情境 (最差 10% 運氣)", f"{int(p10[-1]):,} 元", f"{(p10[-1]/total_invested - 1)*100:+.1f}% vs 總本金")
        m2.metric("🌤️ 中性情境 (50% 中位數)", f"{int(p50[-1]):,} 元", f"{(p50[-1]/total_invested - 1)*100:+.1f}% vs 總本金")
        m3.metric("☀️ 樂觀情境 (最佳 10% 運氣)", f"{int(p90[-1]):,} 元", f"{(p90[-1]/total_invested - 1)*100:+.1f}% vs 總本金")

        # 繪製扇形機率分布圖（取每 5 個交易日繪圖以保持手機端極致流暢）
        step = 5
        x_plot = years_axis[::step]
        fig = go.Figure()

        # 90% 樂觀上緣
        fig.add_trace(go.Scatter(
            x=x_plot, y=p90[::step], mode="lines", name="☀️ 樂觀情境 (90th)",
            line=dict(width=2, color="#2ECC71"), hovertemplate="%{y:,.0f} 元"
        ))
        # 10% 悲觀下緣（填滿 10%~90% 扇形區間）
        fig.add_trace(go.Scatter(
            x=x_plot, y=p10[::step], mode="lines", name="🌧️ 悲觀情境 (10th)",
            line=dict(width=2, color="#E74C3C"), fill="tonexty",
            fillcolor="rgba(46, 204, 113, 0.15)", hovertemplate="%{y:,.0f} 元"
        ))
        # 50% 中位數主線
        fig.add_trace(go.Scatter(
            x=x_plot, y=p50[::step], mode="lines", name="🌤️ 中性中位數 (50th)",
            line=dict(width=3.5, color="#F39C12"), hovertemplate="%{y:,.0f} 元"
        ))

        # 累積投入成本參考線
        cost_line = initial_cap + (monthly_add * np.floor(np.arange(n_days + 1) / 21))
        fig.add_trace(go.Scatter(
            x=x_plot, y=cost_line[::step], mode="lines", name="💵 累積投入總本金",
            line=dict(width=2, dash="dash", color="#888888"), hovertemplate="%{y:,.0f} 元"
        ))

        fig.update_layout(
            title=f"{lbl} 未來 {sim_years} 年資產機率扇形圖（500 次模擬）",
            hovermode="x unified",
            xaxis=dict(title="未來經過年數 (年)", fixedrange=True),
            yaxis=dict(title="預估資產總值 (元)", fixedrange=True),
            legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0),
            margin=dict(l=15, r=15, t=55, b=15),
            height=480
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
