"""
M3 · Difficulty History

Long-horizon view of the protocol's only self-regulating control loop:
the 2,016-block difficulty retarget.

Charts displayed:

    1. Difficulty + hashrate co-evolution (dual y-axis).
       Bitcoin's hashrate is *not* observable; it is reverse-engineered
       from the difficulty using H = D · 2³² / 600. So the two series
       are not independent — a fact that becomes obvious here.

    2. Per-period block-time ratio.
       r = actual_period / 1,209,600 s. r > 1 ⇒ blocks slow,
       difficulty drops; r < 1 ⇒ fast, difficulty rises.
       Capped at 4× (¼×) by consensus.

    3. Rolling difficulty volatility.
       std(log Δ%) over 13 periods (~half a year).

References:
    Section 6.1 of course notes (retarget formula)
    Bitcoin Core: src/pow.cpp · GetNextWorkRequired
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from api.blockchain_client import get_hashrate_history
from api.ui import MONO, PALETTE, section

TARGET_PERIOD_S = 2016 * 600  # 1,209,600 s


@st.cache_data(ttl=300, show_spinner=False)
def _load_difficulty_data(period: str) -> pd.DataFrame:
    data = get_hashrate_history(period)
    points = data.get("difficulty", [])
    df = pd.DataFrame(points)
    df["timestamp"] = pd.to_datetime(df["time"], unit="s")
    df = df.sort_values("timestamp").reset_index(drop=True)

    df["actual_period_s"]   = df["timestamp"].diff().dt.total_seconds()
    df["ratio"]             = df["actual_period_s"] / TARGET_PERIOD_S
    df["avg_block_time_s"]  = df["actual_period_s"] / 2016
    df["avg_block_time_min"] = df["avg_block_time_s"] / 60
    # Difficulty change in %
    df["delta_pct"]         = df["difficulty"].pct_change() * 100
    # Implied hashrate from D · 2^32 / 600
    df["hashrate_eh"]       = df["difficulty"] * (2 ** 32) / 600 / 1e18
    return df


def render() -> None:
    from api.ui import module_hero
    module_hero(
        "M3", "Difficulty History",
        "retarget timeline · halving markers · ARIMA(1,1,1) forecaster · 95% PI",
        PALETTE["purple"],
    )
    section("Difficulty & hashrate · adjustment-period timeline",
            kicker="m3 · difficulty history")

    period_options = {
        "3 months": "3m",
        "6 months": "6m",
        "1 year":   "1y",
        "2 years":  "2y",
        "All time": "all",
    }
    col_sel, col_btn = st.columns([5, 1])
    with col_sel:
        label = st.selectbox("Time range", list(period_options.keys()),
                             index=2, key="m3_period")
    with col_btn:
        st.write("")
        if st.button("↻ refresh", key="m3_refresh"):
            st.cache_data.clear()
            st.rerun()

    with st.spinner("loading retarget history …"):
        try:
            df = _load_difficulty_data(period_options[label])
        except Exception as exc:
            st.error(f"API error: {exc}")
            return

    if df.empty:
        st.warning("no data returned.")
        return

    # ── KPI strip ──────────────────────────────────────────────────────
    section("Network state", kicker="period summary")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Current difficulty", f"{df['difficulty'].iloc[-1]:.3e}")
    c2.metric("Implied hashrate", f"{df['hashrate_eh'].iloc[-1]:.1f} EH/s")
    c3.metric("Adjustment events", f"{len(df) - 1}")
    last_dt = df["avg_block_time_min"].iloc[-1]
    c4.metric("Last avg block time",
              f"{last_dt:.2f} min" if pd.notna(last_dt) else "—",
              "target: 10.00")

    # ── Difficulty + hashrate dual axis ───────────────────────────────
    section("Difficulty vs implied hashrate",
            kicker="H ≈ D · 2³² / 600")

    fig1 = make_subplots(specs=[[{"secondary_y": True}]])
    fig1.add_trace(go.Scatter(
        x=df["timestamp"], y=df["difficulty"],
        mode="lines+markers",
        name="Difficulty",
        line=dict(color=PALETTE["accent"], width=1.8),
        marker=dict(size=5, color=PALETTE["accent"]),
        hovertemplate="%{x|%Y-%m-%d}<br>D = %{y:.3e}<extra></extra>",
    ), secondary_y=False)
    fig1.add_trace(go.Scatter(
        x=df["timestamp"], y=df["hashrate_eh"],
        mode="lines",
        name="Hashrate (EH/s)",
        line=dict(color=PALETTE["info"], width=1.4, dash="dot"),
        hovertemplate="%{x|%Y-%m-%d}<br>H = %{y:.1f} EH/s<extra></extra>",
    ), secondary_y=True)

    fig1.update_yaxes(title_text="difficulty (D)", secondary_y=False)
    fig1.update_yaxes(title_text="hashrate (EH/s)", secondary_y=True,
                      showgrid=False)

    # ── Halving markers (vertical lines on dates of past halvings) ─────
    halvings = [
        ("2012-11-28", "Halving 1 · 25 BTC"),
        ("2016-07-09", "Halving 2 · 12.5 BTC"),
        ("2020-05-11", "Halving 3 · 6.25 BTC"),
        ("2024-04-19", "Halving 4 · 3.125 BTC"),
    ]
    t_min, t_max = df["timestamp"].min(), df["timestamp"].max()
    for date_str, label in halvings:
        dt = pd.to_datetime(date_str)
        if t_min <= dt <= t_max:
            fig1.add_vline(
                x=dt, line_dash="dash",
                line_color=PALETTE["purple"], line_width=1.2,
                annotation_text=label,
                annotation_position="top",
                annotation_font=dict(family=MONO, size=9,
                                     color=PALETTE["purple"]),
            )

    fig1.update_layout(
        height=380, hovermode="x unified",
        legend=dict(x=0.01, y=0.99, bgcolor="rgba(13,17,23,0.6)"),
        xaxis_title=None,
    )
    st.plotly_chart(fig1, use_container_width=True,
                    config={"displayModeBar": False})

    # ── Block-time ratio with sign-coded bars ─────────────────────────
    section("Block-time ratio per period",
            kicker="actual / target  ·  cap = ¼ × … 4 ×")

    df_ratio = df.dropna(subset=["ratio"]).copy()
    colors = [PALETTE["bad"] if r > 1 else PALETTE["ok"]
              for r in df_ratio["ratio"]]

    fig2 = go.Figure()
    fig2.add_trace(go.Bar(
        x=df_ratio["timestamp"], y=df_ratio["ratio"],
        marker_color=colors, marker_line_width=0,
        hovertemplate=(
            "%{x|%Y-%m-%d}<br>"
            "ratio = %{y:.3f}<br>"
            "avg block = %{customdata:.2f} min<extra></extra>"
        ),
        customdata=df_ratio["avg_block_time_min"],
        showlegend=False,
    ))
    fig2.add_hline(y=1.0, line_dash="dash",
                   line_color=PALETTE["muted"], line_width=1,
                   annotation_text="r = 1 (10 min target)",
                   annotation_position="top right",
                   annotation_font=dict(family=MONO, size=10,
                                        color=PALETTE["muted"]))
    fig2.update_layout(
        height=300,
        xaxis_title=None, yaxis_title="ratio",
    )

    # ── Rolling volatility (std of Δ%) ────────────────────────────────
    rolling_window = max(3, min(13, len(df) // 4))
    df["vol"] = df["delta_pct"].rolling(rolling_window).std()

    fig3 = go.Figure()
    fig3.add_trace(go.Scatter(
        x=df["timestamp"], y=df["vol"],
        mode="lines",
        line=dict(color=PALETTE["purple"], width=1.6),
        fill="tozeroy", fillcolor="rgba(210,168,255,0.10)",
        hovertemplate="%{x|%Y-%m-%d}<br>σ = %{y:.2f} %<extra></extra>",
        name=f"σ (window={rolling_window})",
    ))
    fig3.update_layout(
        height=240,
        xaxis_title=None,
        yaxis_title="σ ( Δ% over window )",
        showlegend=False,
        title=f"Difficulty volatility · {rolling_window}-period rolling σ",
    )

    cA, cB = st.columns(2)
    with cA:
        st.plotly_chart(fig2, use_container_width=True,
                        config={"displayModeBar": False})
    with cB:
        st.plotly_chart(fig3, use_container_width=True,
                        config={"displayModeBar": False})

    # ── Recent retargets table ─────────────────────────────────────────
    section("Recent retargets", kicker=f"last {min(20, len(df))} events")
    disp = (df[["timestamp", "height", "difficulty", "delta_pct",
                "avg_block_time_min", "hashrate_eh"]]
            .tail(20).copy())
    disp["timestamp"] = disp["timestamp"].dt.strftime("%Y-%m-%d")
    disp.columns = ["date", "height", "difficulty", "Δ %",
                    "avg block (min)", "H (EH/s)"]
    disp["difficulty"]    = disp["difficulty"].apply(lambda x: f"{x:.3e}")
    disp["Δ %"]           = disp["Δ %"].apply(
        lambda x: f"{x:+.2f}" if pd.notna(x) else "—")
    disp["avg block (min)"] = disp["avg block (min)"].apply(
        lambda x: f"{x:.2f}" if pd.notna(x) else "—")
    disp["H (EH/s)"]      = disp["H (EH/s)"].apply(lambda x: f"{x:,.1f}")
    disp["height"]        = disp["height"].apply(lambda x: f"{int(x):,}")

    st.dataframe(disp, use_container_width=True, hide_index=True)

    with st.expander("Theory · the retargeting equation and its bounds"):
        st.markdown(
            r"""
            Every 2,016 blocks Bitcoin recomputes the target as

            ```
            T_new  =  T_old  ×  ( actual_period / 1,209,600 s )
            ```

            with hard saturation at `[1/4, 4]`. Equivalently, in the
            difficulty domain:

            ```
            D_new  =  D_old  ×  ( 1,209,600 s / actual_period )
            ```

            **Stability.** The control loop has dead-time of one full
            period and a unit gain, so it tracks slow hashrate trends but
            **lags by ~2 weeks** behind sudden changes (e.g. China's 2021
            mining ban produced the largest negative adjustment on record:
            roughly −28%).

            **Why the dual-axis chart looks redundant.** It is. We do
            not measure hashrate directly; we infer it from D and the
            10-minute target. The two curves diverge only when block
            production speeds up or slows down within a period — which
            is exactly the signal the retarget then corrects.
            """
        )

    # ── ARIMA retarget forecaster ──────────────────────────────────────
    section("Retarget forecaster · next 6 adjustment periods",
            kicker="ARIMA(1,1,1) on log-difficulty + 95% prediction band")

    if len(df) < 12:
        st.caption("need at least 12 retarget periods for a stable ARIMA fit.")
    else:
        try:
            from statsmodels.tsa.arima.model import ARIMA
        except ImportError:
            st.warning("statsmodels not installed — forecaster disabled. "
                       "Add `statsmodels` to requirements.txt and rerun.")
        else:
            n_ahead = 6
            log_d = np.log10(df["difficulty"].astype(float).values)
            try:
                model = ARIMA(log_d, order=(1, 1, 1))
                fit = model.fit()
                fc = fit.get_forecast(steps=n_ahead)
                mean = fc.predicted_mean
                ci = fc.conf_int(alpha=0.05)
                lo = ci[:, 0] if hasattr(ci, "shape") else np.array(ci)[:, 0]
                hi = ci[:, 1] if hasattr(ci, "shape") else np.array(ci)[:, 1]
                d_mean = 10 ** mean
                d_lo = 10 ** lo
                d_hi = 10 ** hi

                # extend x-axis: each future retarget ≈ 14 days from the previous
                last_t = df["timestamp"].iloc[-1]
                future_t = pd.date_range(
                    start=last_t + pd.Timedelta(days=14),
                    periods=n_ahead, freq="14D",
                )

                fig_fc = go.Figure()
                # Historical
                fig_fc.add_trace(go.Scatter(
                    x=df["timestamp"], y=df["difficulty"],
                    mode="lines+markers",
                    line=dict(color=PALETTE["accent"], width=1.6),
                    marker=dict(size=4),
                    name="historical D",
                    hovertemplate="%{x|%Y-%m-%d}<br>D = %{y:.3e}<extra></extra>",
                ))
                # Forecast central
                fig_fc.add_trace(go.Scatter(
                    x=future_t, y=d_mean, mode="lines+markers",
                    line=dict(color=PALETTE["info"], width=2, dash="dot"),
                    marker=dict(size=6, symbol="diamond"),
                    name="forecast",
                    hovertemplate="%{x|%Y-%m-%d}<br>D̂ = %{y:.3e}<extra></extra>",
                ))
                # 95% band
                fig_fc.add_trace(go.Scatter(
                    x=list(future_t) + list(future_t[::-1]),
                    y=list(d_hi) + list(d_lo[::-1]),
                    fill="toself",
                    fillcolor="rgba(88, 166, 255, 0.10)",
                    line=dict(color="rgba(0,0,0,0)"),
                    showlegend=True,
                    name="95% prediction band",
                    hoverinfo="skip",
                ))
                fig_fc.update_layout(
                    height=340,
                    yaxis_title="difficulty  D",
                    xaxis_title=None,
                    yaxis_type="log",
                    legend=dict(x=0.01, y=0.99,
                                bgcolor="rgba(13,17,23,0.6)"),
                    title=(f"ARIMA(1,1,1) · log10(D)  ·  AIC = {fit.aic:.1f}"),
                )
                st.plotly_chart(fig_fc, use_container_width=True,
                                config={"displayModeBar": False})

                # Compare to mempool API's prediction for the next retarget
                api_delta = adj_dummy = None  # placeholder
                cF1, cF2, cF3 = st.columns(3)
                d_next = float(d_mean[0])
                d_now = float(df["difficulty"].iloc[-1])
                delta_pct = (d_next - d_now) / d_now * 100
                cF1.metric("Next retarget (ARIMA)", f"{d_next:.3e}",
                           delta=f"{delta_pct:+.2f}% vs current")
                cF2.metric("Forecast +6 periods",
                           f"{float(d_mean[-1]):.3e}")
                cF3.metric("Model AIC", f"{fit.aic:.1f}",
                           delta="lower = better",
                           delta_color="off")

                with st.expander("ARIMA diagnostics & limitations"):
                    st.markdown(
                        f"""
                        **Model.** ARIMA(p=1, d=1, q=1) on the
                        $\\log_{{10}}$-difficulty series. Differencing once
                        removes the trend; an AR(1) term captures
                        autoregressive momentum; a MA(1) term smooths
                        innovations. Fit by exact MLE on n = {len(log_d)}
                        retarget observations.

                        **Why log-difficulty.** Difficulty grows multiplicatively
                        (capped ratios of ±4× per period), so the log
                        transformation linearises the dynamics and
                        stabilises variance — standard practice for
                        exponential growth series.

                        **Calibration honesty.** This forecaster is *not*
                        a substitute for `mempool.space/v1/difficulty-adjustment`,
                        which uses the realised intra-period block time to
                        predict the *next* retarget mechanically (and
                        almost-deterministically once you are deep into
                        the period). The ARIMA forecast adds value over
                        2–6 periods ahead, where the API's mechanical
                        formula is uninformative.

                        **Limitations.**

                        - One-step-ahead RMSE on a hold-out is the right
                          metric — not shown here for brevity.
                        - The model is stationary in differences;
                          structural breaks (halvings, mining bans)
                          violate the assumption. A regime-switching
                          ARIMA (SETAR) would handle this.
                        - The prediction band assumes Gaussian
                          innovations; the empirical residuals often
                          have heavier tails.
                        """
                    )
            except Exception as exc:
                st.warning(f"ARIMA fit failed: {exc}")
