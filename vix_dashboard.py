import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, date, timedelta
import json
import os

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Portfolio T · VIX Monitor",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Style ─────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;600&display=swap');

  html, body, [class*="css"] {
    font-family: 'IBM Plex Sans', sans-serif;
    background: #0d1117;
    color: #e6edf3;
  }
  .stApp { background: #0d1117; }

  /* metric cards */
  .metric-card {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 10px;
    padding: 18px 20px;
    text-align: center;
  }
  .metric-label {
    font-size: 11px;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    color: #8b949e;
    margin-bottom: 6px;
  }
  .metric-value {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 32px;
    font-weight: 600;
    line-height: 1;
  }

  /* zone badge */
  .zone-normal  { color: #3fb950; }
  .zone-caution { color: #d29922; }
  .zone-crisis  { color: #f85149; }

  /* allocation table */
  .alloc-row {
    display: flex;
    align-items: center;
    padding: 10px 0;
    border-bottom: 1px solid #21262d;
    gap: 12px;
  }
  .alloc-ticker {
    font-family: 'IBM Plex Mono', monospace;
    font-weight: 600;
    font-size: 14px;
    width: 52px;
    flex-shrink: 0;
    color: #e6edf3;
  }
  .alloc-bar-wrap {
    flex: 1;
    background: #21262d;
    border-radius: 4px;
    height: 8px;
    overflow: hidden;
  }
  .alloc-bar {
    height: 100%;
    border-radius: 4px;
    transition: width 0.6s ease;
  }
  .alloc-pct {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 14px;
    width: 44px;
    text-align: right;
    flex-shrink: 0;
    color: #c9d1d9;
  }
  .alloc-changed {
    font-size: 10px;
    width: 14px;
    text-align: center;
    flex-shrink: 0;
  }

  /* section headers */
  .section-title {
    font-size: 11px;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: #8b949e;
    margin: 24px 0 12px;
    border-bottom: 1px solid #21262d;
    padding-bottom: 6px;
  }

  /* info boxes */
  .info-box {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 14px 16px;
    font-size: 13px;
    color: #c9d1d9;
    margin-bottom: 8px;
  }
  .info-box strong { color: #e6edf3; }

  /* zone pill */
  .zone-pill {
    display: inline-block;
    padding: 4px 14px;
    border-radius: 20px;
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 0.5px;
  }
  .pill-normal  { background: #1f3a24; color: #3fb950; border: 1px solid #2ea043; }
  .pill-caution { background: #2d2008; color: #d29922; border: 1px solid #9e6a03; }
  .pill-crisis  { background: #3b0d0c; color: #f85149; border: 1px solid #da3633; }

  /* hide streamlit branding */
  #MainMenu, footer, header { visibility: hidden; }
  .block-container { padding-top: 24px; padding-bottom: 40px; }

  /* mobile tweaks */
  @media (max-width: 768px) {
    .metric-value { font-size: 26px; }
  }
</style>
""", unsafe_allow_html=True)

# ── Constants ─────────────────────────────────────────────────────────────────
BASE = {
    "AVUV": 28, "AVDV": 17, "QMOM": 20,
    "IMOM": 13, "IQLT": 12, "AVES": 10, "BOXX": 0,
}
CAUTION = {
    "AVUV": 28, "AVDV": 17, "QMOM": 10,
    "IMOM": 6.5, "IQLT": 12, "AVES": 10, "BOXX": 16.5,
}
CRISIS = {
    "AVUV": 28, "AVDV": 17, "QMOM": 0,
    "IMOM": 0, "IQLT": 12, "AVES": 10, "BOXX": 33,
}

TICKER_COLORS = {
    "AVUV": "#58a6ff", "AVDV": "#79c0ff",
    "QMOM": "#3fb950", "IMOM": "#56d364",
    "IQLT": "#d2a8ff", "AVES": "#ffa657",
    "BOXX": "#8b949e",
}

ALERT_LOG_FILE = "vix_alert_log.json"

# ── Helper: load/save alert log ───────────────────────────────────────────────
def load_alert_log():
    if os.path.exists(ALERT_LOG_FILE):
        with open(ALERT_LOG_FILE) as f:
            return json.load(f)
    return {"last_zone": "normal", "last_trigger_time": None, "last_trigger_zone": None}

def save_alert_log(data):
    with open(ALERT_LOG_FILE, "w") as f:
        json.dump(data, f)

# ── Helper: VIX data ──────────────────────────────────────────────────────────
@st.cache_data(ttl=300)   # cache 5 min
def fetch_vix():
    try:
        vix = yf.Ticker("^VIX")
        hist = vix.history(period="1y")
        if hist.empty:
            return None, None
        current = float(hist["Close"].iloc[-1])
        return current, hist
    except Exception as e:
        return None, None

# ── Helper: zone logic ────────────────────────────────────────────────────────
def get_zone(vix_val):
    if vix_val is None:
        return "unknown"
    if vix_val < 20:
        return "normal"
    elif vix_val < 40:
        return "caution"
    else:
        return "crisis"

def get_allocation(zone):
    if zone == "caution":
        return CAUTION
    elif zone == "crisis":
        return CRISIS
    else:
        return BASE

# ── Helper: next monthly rebalance (first trading day of next month) ──────────
def days_to_rebalance():
    today = date.today()
    # 第一個交易日 = 當月第一個非週末日 (簡化：不考慮假日)
    first_next = date(today.year + (today.month // 12), (today.month % 12) + 1, 1)
    delta = (first_next - today).days
    return delta, first_next.strftime("%Y/%m/%d")

# ── Render allocation table ───────────────────────────────────────────────────
def render_allocation(alloc, prev_alloc=None):
    rows_html = ""
    for ticker, pct in alloc.items():
        color = TICKER_COLORS.get(ticker, "#8b949e")
        bar_w = min(pct * 3.3, 100)   # scale: 30% → ~99px
        changed = ""
        if prev_alloc:
            diff = pct - prev_alloc.get(ticker, pct)
            if diff > 0.1:
                changed = '<span style="color:#3fb950">▲</span>'
            elif diff < -0.1:
                changed = '<span style="color:#f85149">▼</span>'
        rows_html += f"""
        <div class="alloc-row">
          <span class="alloc-ticker">{ticker}</span>
          <div class="alloc-bar-wrap">
            <div class="alloc-bar" style="width:{bar_w}%;background:{color}"></div>
          </div>
          <span class="alloc-pct">{pct:.1f}%</span>
          <span class="alloc-changed">{changed}</span>
        </div>"""
    st.markdown(rows_html, unsafe_allow_html=True)

# ── VIX chart ─────────────────────────────────────────────────────────────────
def render_chart(hist, current_vix):
    fig = go.Figure()

    # fill zones
    x0, x1 = hist.index[0], hist.index[-1]
    fig.add_hrect(y0=0,  y1=20, fillcolor="rgba(63,185,80,0.05)",  line_width=0, layer="below")
    fig.add_hrect(y0=20, y1=40, fillcolor="rgba(210,153,34,0.07)", line_width=0, layer="below")
    fig.add_hrect(y0=40, y1=100,fillcolor="rgba(248,81,73,0.07)",  line_width=0, layer="below")

    # VIX line
    fig.add_trace(go.Scatter(
        x=hist.index, y=hist["Close"],
        mode="lines",
        line=dict(color="#58a6ff", width=1.8),
        fill="tozeroy",
        fillcolor="rgba(88,166,255,0.06)",
        name="VIX",
        hovertemplate="<b>%{x|%Y-%m-%d}</b><br>VIX: %{y:.2f}<extra></extra>",
    ))

    # threshold lines
    for level, color, label in [(20, "#d29922", "20 警戒"), (40, "#f85149", "40 危機")]:
        fig.add_hline(
            y=level, line=dict(color=color, width=1.2, dash="dash"),
            annotation_text=label,
            annotation_position="top right",
            annotation_font=dict(color=color, size=11),
        )

    # current dot
    if current_vix:
        fig.add_trace(go.Scatter(
            x=[hist.index[-1]], y=[current_vix],
            mode="markers",
            marker=dict(size=9, color="#ffffff", line=dict(width=2, color="#58a6ff")),
            name="今日",
            hovertemplate=f"今日 VIX: {current_vix:.2f}<extra></extra>",
        ))

    fig.update_layout(
        paper_bgcolor="#0d1117",
        plot_bgcolor="#0d1117",
        font=dict(family="IBM Plex Mono", color="#8b949e", size=11),
        margin=dict(l=10, r=10, t=10, b=10),
        height=260,
        showlegend=False,
        xaxis=dict(
            gridcolor="#21262d", showgrid=True,
            tickfont=dict(size=10), zeroline=False,
        ),
        yaxis=dict(
            gridcolor="#21262d", showgrid=True,
            tickfont=dict(size=10), zeroline=False,
            range=[0, max(60, (current_vix or 0) * 1.2)],
        ),
        hovermode="x unified",
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

# title
st.markdown("""
<div style="display:flex;align-items:baseline;gap:12px;margin-bottom:4px">
  <span style="font-family:'IBM Plex Mono',monospace;font-size:22px;font-weight:600;color:#e6edf3">Portfolio T</span>
  <span style="font-size:13px;color:#8b949e;letter-spacing:1px">VIX MONITOR</span>
</div>
""", unsafe_allow_html=True)

# fetch data
current_vix, hist = fetch_vix()
zone = get_zone(current_vix)
alloc = get_allocation(zone)
prev_alloc = None

# alert log
log = load_alert_log()
if zone != log["last_zone"] and zone in ("caution", "crisis"):
    log["last_trigger_time"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    log["last_trigger_zone"] = zone
log["last_zone"] = zone
save_alert_log(log)

# ── Top metrics ───────────────────────────────────────────────────────────────
days_left, rebal_date = days_to_rebalance()

zone_class = {"normal": "zone-normal", "caution": "zone-caution", "crisis": "zone-crisis"}.get(zone, "")
zone_label = {"normal": "正常", "caution": "警戒", "crisis": "危機"}.get(zone, "—")
pill_class = {"normal": "pill-normal", "caution": "pill-caution", "crisis": "pill-crisis"}.get(zone, "")

vix_display = f"{current_vix:.2f}" if current_vix else "N/A"
vix_color = {"normal": "#3fb950", "caution": "#d29922", "crisis": "#f85149"}.get(zone, "#8b949e")

col1, col2, col3 = st.columns(3)
with col1:
    st.markdown(f"""
    <div class="metric-card">
      <div class="metric-label">VIX 指數</div>
      <div class="metric-value" style="color:{vix_color}">{vix_display}</div>
    </div>""", unsafe_allow_html=True)

with col2:
    st.markdown(f"""
    <div class="metric-card">
      <div class="metric-label">目前區間</div>
      <div style="margin-top:6px">
        <span class="zone-pill {pill_class}">{zone_label}</span>
      </div>
    </div>""", unsafe_allow_html=True)

with col3:
    st.markdown(f"""
    <div class="metric-card">
      <div class="metric-label">距下次再平衡</div>
      <div class="metric-value" style="color:#c9d1d9">{days_left}<span style="font-size:16px;color:#8b949e"> 天</span></div>
      <div style="font-size:11px;color:#8b949e;margin-top:4px">{rebal_date}</div>
    </div>""", unsafe_allow_html=True)

# ── Allocation ────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">持股配置</div>', unsafe_allow_html=True)

# show note if changed from base
if zone == "caution":
    prev_alloc = BASE
    st.markdown("""<div style="font-size:12px;color:#d29922;margin-bottom:10px">
    ⚠️ VIX 20–40：QMOM/IMOM 各減半，16.5% 移入 BOXX</div>""", unsafe_allow_html=True)
elif zone == "crisis":
    prev_alloc = BASE
    st.markdown("""<div style="font-size:12px;color:#f85149;margin-bottom:10px">
    🚨 VIX &gt; 40：QMOM/IMOM 歸零，33% 移入 BOXX</div>""", unsafe_allow_html=True)

render_allocation(alloc, prev_alloc)

# total sanity check
total = sum(alloc.values())
st.markdown(f'<div style="font-size:11px;color:#8b949e;text-align:right;margin-top:6px">合計 {total:.1f}%</div>', unsafe_allow_html=True)

# ── VIX Chart ─────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">VIX 近一年走勢</div>', unsafe_allow_html=True)
if hist is not None:
    render_chart(hist, current_vix)
else:
    st.warning("無法取得 VIX 歷史資料，請檢查網路連線。")

# ── Info boxes ────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">系統資訊</div>', unsafe_allow_html=True)

last_time = log.get("last_trigger_time")
last_zone_str = {"caution": "⚠️ 警戒", "crisis": "🚨 危機"}.get(log.get("last_trigger_zone"), "—")
if last_time:
    st.markdown(f"""
    <div class="info-box">
      🔔 <strong>上次觸發警報</strong>｜{last_zone_str}｜{last_time}
    </div>""", unsafe_allow_html=True)
else:
    st.markdown("""
    <div class="info-box">🔔 <strong>上次觸發警報</strong>｜尚未觸發</div>
    """, unsafe_allow_html=True)

fetch_time = datetime.now().strftime("%H:%M:%S")
st.markdown(f"""
<div class="info-box">
  🕐 <strong>資料更新</strong>｜{fetch_time}（快取 5 分鐘，手動重新整理即更新）
</div>""", unsafe_allow_html=True)

# VIX zone rules reference
with st.expander("📋 VIX 區間規則對照", expanded=False):
    rules = {
        "正常 (< 20)":   BASE,
        "警戒 (20–40)":  CAUTION,
        "危機 (> 40)":   CRISIS,
    }
    for label, r in rules.items():
        cols = st.columns([2] + [1]*7)
        cols[0].markdown(f"**{label}**")
        for i, (t, p) in enumerate(r.items()):
            cols[i+1].markdown(f"`{t}` {p}%")

# manual refresh
st.markdown("<br>", unsafe_allow_html=True)
col_btn, _ = st.columns([1, 3])
with col_btn:
    if st.button("🔄 立即重新整理", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
