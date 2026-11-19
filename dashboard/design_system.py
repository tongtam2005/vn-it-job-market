"""Shared presentation only: no queries, credentials, session identity or writes."""
from functools import lru_cache
from html import escape
from pathlib import Path
import textwrap

import streamlit as st

BLUE = "#1D4ED8"
PALETTE = [BLUE, "#0369A1", "#0F766E", "#6D28D9", "#B45309", "#475569"]


@lru_cache(maxsize=2)
def _stylesheet(modified_ns):
    return Path(__file__).with_name("assets").joinpath("theme.css").read_text(encoding="utf-8")


def apply_theme():
    path = Path(__file__).with_name("assets").joinpath("theme.css")
    st.markdown(f"<style>{_stylesheet(path.stat().st_mtime_ns)}</style>", unsafe_allow_html=True)


def brand_header():
    st.html('''<header class="bi-header">
        <div class="bi-brand"><span class="bi-logo" aria-hidden="true">▥</span>
        <div><div class="bi-eyebrow">THỊ TRƯỜNG VIỆC LÀM CNTT VIỆT NAM</div>
        <div class="bi-brand-title">Vietnam IT Job Market Analytics</div>
        <div class="bi-brand-description">Khám phá thị trường việc làm CNTT Việt Nam qua dữ liệu.</div>
        <div class="bi-header-tags"><span>Xu hướng tuyển dụng</span><span>Kỹ năng công nghệ</span><span>Cơ hội nghề nghiệp</span></div>
        </div></div>
        <div class="bi-header-note bi-vn-clock" id="bi-vn-clock">
        <strong>GIỜ VIỆT NAM · UTC+7</strong>
        <div class="bi-clock-face"><span class="bi-clock-icon" aria-hidden="true">☀</span>
        <time class="bi-clock-time" aria-label="Giờ Việt Nam">--:--:--</time></div>
        <div class="bi-clock-date"></div><div class="bi-clock-period"></div>
        </div></header>
        <script>
        (() => {
            const root = document.getElementById('bi-vn-clock');
            if (!root) return;
            clearInterval(window.__vnJobClockTimer);
            const zone = 'Asia/Ho_Chi_Minh';
            const clock = new Intl.DateTimeFormat('vi-VN', {
                timeZone: zone, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
            });
            const calendar = new Intl.DateTimeFormat('vi-VN', {
                timeZone: zone, weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric'
            });
            function tick() {
                if (!root.isConnected) { clearInterval(window.__vnJobClockTimer); return; }
                const now = new Date();
                const hour = Number(clock.formatToParts(now).find(part => part.type === 'hour').value);
                const day = hour >= 6 && hour < 18;
                root.dataset.period = day ? 'day' : 'night';
                root.querySelector('time').textContent = clock.format(now);
                root.querySelector('time').dateTime = now.toISOString();
                root.querySelector('.bi-clock-date').textContent = calendar.format(now);
                root.querySelector('.bi-clock-icon').textContent = day ? '☀' : '☾';
                root.querySelector('.bi-clock-period').textContent = day ? 'Ban ngày' : 'Ban đêm';
            }
            tick();
            window.__vnJobClockTimer = setInterval(tick, 1000);
        })();
        </script>''', unsafe_allow_javascript=True)


def section_header(title, caption=""):
    st.markdown(f'<div class="bi-section"><h3>{escape(title)}</h3>'
                f'<p>{escape(caption)}</p></div>', unsafe_allow_html=True)


def apply_chart_style(fig, height=350):
    fig.update_layout(
        template="plotly_white", height=height,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=18, t=12, b=12),
        font=dict(family='Segoe UI, Arial, sans-serif', color="#334155", size=14),
        colorway=PALETTE, showlegend=False,
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#CBD5E1", font_color="#1F2937"),
    )
    fig.update_xaxes(showgrid=True, gridcolor="#E2E8F0", zeroline=False,
                     showline=False, automargin=True, tickfont=dict(color="#334155", size=13), nticks=5)
    fig.update_yaxes(showgrid=False, zeroline=False, showline=False,
                     automargin=True, tickfont=dict(color="#334155", size=13))
    return fig


def wrap_chart_labels(values, width=26):
    """Wrap tick text only; original category keys and hover data stay intact."""
    return ["<br>".join(escape(part) for part in textwrap.wrap(str(value), width=width,
            break_long_words=False, break_on_hyphens=False)) for value in values]
