# dca_retire.py
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from etf_config import format_label
from metrics import fetch_full_history

def render_dca_retire_tab(tickers: list, start_date, end_date):
    st.subheader("💰 定期定額 (DCA) 與退休提領模擬器")
    if not tickers:
        st.info("💡 請先在上方選單**勾選至少 1 檔 ETF**（例如 `0050` 或 `00713`），即可在此進行資金模擬！")
        return

    mode = st.radio(
        "🎯 選擇模擬人生階段：",
        ["🌱 累積期：每月定期定額存股 (DCA)", "🏖️ 退休期：單筆本金＋定期提領生活費"],
        horizontal=True
    )

    c1, c2 = st.columns(2)
    if mode.startswith("🌱"):
        with c1:
            monthly_invest = st.number_input("每月投入本金（元）", min_value=1000, max_value=1000000, value=10000, step=1000)
        with c2:
            initial_lump = st.number_input("期初額外單筆投入（元，可為 0）", min_value=0, max_value=50000000, value=0, step=10000)
    else:
        with c1:
            initial_lump = st.number_input("退休初期投入總本金（元）", min_value=100000, max_value=100000000, value=10000000, step=500000)
        with c2:
            withdraw_rate = st.number_input("每年提領生活費比例（%，如 4% 法則）", min_value=1.0, max_value=15.0, value=4.0, step=0.5)

    if st.button("🚀 開始執行資金現金流模擬", type="primary", use_container_width=True):
        if start_date >= end_date:
            st.error("⚠️ 終止日期必須晚於起始日期！")
            return

        summary_rows = []
        asset_curves = {}
        cost_curve = None

        with st.spinner("📡 正在逐月模擬真實扣款與提領現金流..."):
            for t in tickers:
                lbl = format_label(t)
                full_s = fetch_full_history(t)
                if full_s.empty:
                    continue

                mask = (full_s.index.date >= start_date) & (full_s.index.date <= end_date)
                sub_s = full_s.loc[mask]
                if len(sub_s) < 20:
                    st.warning(f"⚠️ **{lbl}** 在所選區間內交易日過少，已略過。")
                    continue

                # 取得每月第一個交易日（模擬每月固定扣款/提領日）
                monthly_first_dates = set(sub_s.groupby(sub_s.index.to_period("M")).head(1).index)
                first_day = sub_s.index[0]

                shares = 0.0
                total_cost = 0.0
                total_withdrawn = 0.0
                daily_values = []
                daily_costs = []

                if mode.startswith("🌱"):
                    # 累積期：期初單筆 + 每月第一個交易日定期定額買進
                    if initial_lump > 0:
                        shares += initial_lump / float(sub_s.loc[first_day])
                        total_cost += initial_lump

                    for dt, price in sub_s.items():
                        p = float(price)
                        if dt in monthly_first_dates:
                            shares += monthly_invest / p
                            total_cost += monthly_invest
                        daily_values.append(shares * p)
                        daily_costs.append(total_cost)

                    final_val = daily_values[-1]
                    net_profit = final_val - total_cost
                    roi_pct = (net_profit / total_cost * 100) if total_cost > 0 else 0.0

                    summary_rows.append({
                        "標的": lbl,
                        "累積投入總本金": f"{int(total_cost):,} 元",
                        "期末資產總值": f"{int(final_val):,} 元",
                        "淨賺金額": f"{int(net_profit):+,} 元",
                        "總報酬率 (%)": round(roi_pct, 2),
                    })
                    asset_curves[lbl] = pd.Series(daily_values, index=sub_s.index)
                    if cost_curve is None or len(daily_costs) > len(cost_curve):
                        cost_curve = pd.Series(daily_costs, index=sub_s.index)

                else:
                    # 退休期：期初投入大筆本金，每月第一個交易日提領 (年提領率/12) 的初始本金作為生活費
                    monthly_withdraw = initial_lump * (withdraw_rate / 100.0) / 12.0
                    shares = initial_lump / float(sub_s.loc[first_day])
                    depleted_date = None

                    for dt, price in sub_s.items():
                        p = float(price)
                        if dt in monthly_first_dates and dt != first_day and shares > 0:
                            sell_shares = monthly_withdraw / p
                            if shares >= sell_shares:
                                shares -= sell_shares
                                total_withdrawn += monthly_withdraw
                            else:
                                total_withdrawn += shares * p
                                shares = 0.0
                                if depleted_date is None:
                                    depleted_date = dt.strftime("%Y-%m-%d")
                        daily_values.append(shares * p)

                    final_val = daily_values[-1]
                    total_wealth = final_val + total_withdrawn
                    summary_rows.append({
                        "標的": lbl,
                        "期初退休本金": f"{int(initial_lump):,} 元",
                        "累計已領生活費": f"{int(total_withdrawn):,} 元",
                        "期末剩餘本金": f"{int(final_val):,} 元",
                        "剩餘本金＋已領總額": f"{int(total_wealth):,} 元",
                        "資產狀態": f"⚠️ {depleted_date} 提領歸零" if depleted_date else "✅ 存活（本金充足）"
                    })
                    asset_curves[lbl] = pd.Series(daily_values, index=sub_s.index)

        if summary_rows:
            st.divider()
            st.subheader("📋 模擬結果總表")
            st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

            df_assets = pd.DataFrame(asset_curves)
            df_assets.index = df_assets.index.strftime("%Y-%m-%d")

            fig = go.Figure()
            for col in df_assets.columns:
                fig.add_trace(go.Scatter(
                    x=df_assets.index, y=df_assets[col], mode="lines", name=col,
                    line=dict(width=2.6), hovertemplate="%{y:,.0f} 元"
                ))

            if mode.startswith("🌱") and cost_curve is not None:
                cost_curve.index = cost_curve.index.strftime("%Y-%m-%d")
                fig.add_trace(go.Scatter(
                    x=cost_curve.index, y=cost_curve.values, mode="lines", name="💵 累積投入本金 (成本線)",
                    line=dict(width=2.5, dash="dash", color="#888888"), hovertemplate="%{y:,.0f} 元"
                ))
            elif not mode.startswith("🌱"):
                fig.add_hline(y=initial_lump, line_width=1.5, line_dash="dash", line_color="#888888", opacity=0.7)

            chart_title = "📈 定期定額資產成長 vs 累積本金走勢（元）" if mode.startswith("🌱") else "🏖️ 退休提領後「剩餘本金」變化走勢（灰色虛線為原始本金）"
            st.subheader(chart_title)
            fig.update_layout(
                hovermode="x unified", xaxis=dict(title="", fixedrange=True),
                yaxis=dict(title="資產金額 (元)", fixedrange=True),
                legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0),
                margin=dict(l=15, r=15, t=20, b=15), height=480
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
