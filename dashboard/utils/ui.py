"""Next-Generation Deep Space & Scientific Telemetry UI System.

Inspired by Palantir Foundry, SpaceX Mission Control, Linear, and Vercel:
- Deep Space Obsidian Void (#050810 / #0A0F1C) with blueprint dot-matrix mesh
- Translucent dark glass panels (backdrop-filter: blur) + 1px glowing borders
- Electric Cyan (#00F0FF) & Neon Indigo (#6366F1) high-contrast telemetry accents
- Space Grotesk / Inter UI headings paired with JetBrains Mono technical readouts
- HUD corner crosshairs, pulsing live LED status pills, hover spotlights, and Lucide SVG icons
"""
from __future__ import annotations

import base64
from html import escape
import textwrap
from typing import Iterable, Sequence

import streamlit as st

# ============================================================================
# SCIENTIFIC TELEMETRY DESIGN TOKENS
# ============================================================================

TOKENS = {
    "bg_void": "#050810",
    "bg_obsidian": "#0A0F1C",
    "bg_glass": "rgba(10, 15, 28, 0.72)",
    "border_hairline": "rgba(255, 255, 255, 0.08)",
    "border_glow": "rgba(0, 240, 255, 0.38)",
    "cyan": "#00F0FF",
    "indigo": "#6366F1",
    "text_primary": "#F8FAFC",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    "emerald": "#10B981",
    "amber": "#F59E0B",
    "rose": "#F43F5E",
}

CHART_PALETTE = [
    "#00F0FF",  # Electric Cyan
    "#6366F1",  # Neon Indigo
    "#38BDF8",  # Orbital Sky
    "#818CF8",  # Periwinkle Vector
    "#14B8A6",  # Quantum Teal
    "#475569",  # Slate Baseline
]

# Minimalist Lucide Vector SVG Paths (24x24 viewBox, 1.75px crisp technical stroke)
_LUCIDE_PATHS: dict[str, str] = {
    "radar": '<path d="M19.07 4.93A10 10 0 0 0 6.99 3.34"/><path d="M4 6h.01"/><path d="M2.29 9.62A10 10 0 1 0 21.31 8.35"/><path d="M16.24 7.76A6 6 0 1 0 8.23 16.67"/><path d="M12 18h.01"/><path d="M17.99 11.66A6 6 0 0 1 15.77 16.67"/><circle cx="12" cy="12" r="2"/><path d="m13.41 10.59 5.66-5.66"/>',
    "activity": '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
    "briefcase": '<rect width="20" height="14" x="2" y="7" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/>',
    "building": '<rect width="16" height="20" x="4" y="2" rx="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01"/><path d="M16 6h.01"/><path d="M12 6h.01"/><path d="M12 10h.01"/><path d="M12 14h.01"/><path d="M16 10h.01"/><path d="M16 14h.01"/><path d="M8 10h.01"/><path d="M8 14h.01"/>',
    "cpu": '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/>',
    "database": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5V19A9 3 0 0 0 21 19V5"/><path d="M3 12A9 3 0 0 0 21 12"/>',
    "dollar": '<line x1="12" x2="12" y1="2" y2="22"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
    "layers": '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
    "terminal": '<polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/>',
    "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "zap": '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "bookmark": '<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/>',
    "send": '<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"/><path d="m21.854 2.147-10.94 10.939"/>',
    "map_pin": '<path d="M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0"/><circle cx="12" cy="10" r="3"/>',
}

# Map legacy emoji or semantic icon names cleanly to Lucide vector icons
_ICON_ALIASES: dict[str, str] = {
    "⚡": "zap",
    "💼": "briefcase",
    "🏢": "building",
    "🏛️": "building",
    "💰": "dollar",
    "💵": "dollar",
    "🧩": "cpu",
    "📈": "activity",
    "🖥️": "terminal",
    "🕷️": "radar",
    "🛡️": "shield",
    "🧪": "activity",
    "📊": "layers",
    "⚠️": "alert",
    "🔎": "radar",
    "📦": "database",
    "⚙️": "cpu",
    "📥": "layers",
    "🕒": "clock",
    "☁️": "database",
    "✅": "check",
    "🗑️": "trash",
    "🗂️": "layers",
    "🙈": "layers",
    "👁️": "radar",
    "📨": "send",
    "🗓️": "clock",
    "📌": "bookmark",
}


def lucide_svg(name: str = "radar", size: int = 16, color: str = "#00F0FF") -> str:
    """Return a sanitizer-proof base64 SVG <img> tag for minimalist Lucide vector icons."""
    key = _ICON_ALIASES.get(name, name)
    inner = _LUCIDE_PATHS.get(key, _LUCIDE_PATHS["radar"])
    raw_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.85" '
        f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>'
    )
    b64 = base64.b64encode(raw_svg.encode("utf-8")).decode("ascii")
    return (
        f'<img src="data:image/svg+xml;base64,{b64}" width="{size}" height="{size}" '
        f'alt="" style="display:inline-block;vertical-align:middle;flex-shrink:0;" />'
    )


# Semantic HUD badge themes: (bg_rgba, fg_hex, border_rgba, dot_hex, pulse_bool, default_label)
STATUS_THEMES: dict[str, tuple[str, str, str, str, bool, str]] = {
    # Job & Moderation lifecycle
    "ACTIVE": ("rgba(16, 185, 129, 0.10)", "#34D399", "rgba(16, 185, 129, 0.35)", "#10B981", True, "Đang hoạt động"),
    "EXPIRED": ("rgba(245, 158, 11, 0.10)", "#FBBF24", "rgba(245, 158, 11, 0.35)", "#F59E0B", False, "Hết hạn"),
    "DELETED": ("rgba(244, 63, 94, 0.10)", "#FB7185", "rgba(244, 63, 94, 0.35)", "#F43F5E", False, "Đã xóa"),
    "NEW": ("rgba(0, 240, 255, 0.10)", "#00F0FF", "rgba(0, 240, 255, 0.38)", "#00F0FF", True, "Mới"),
    "UPDATED": ("rgba(99, 102, 241, 0.14)", "#A5B4FC", "rgba(99, 102, 241, 0.42)", "#6366F1", False, "Đã cập nhật"),
    # Personal Application workflow
    "SAVED": ("rgba(0, 240, 255, 0.10)", "#00F0FF", "rgba(0, 240, 255, 0.36)", "#00F0FF", False, "Đã lưu"),
    "APPLIED": ("rgba(99, 102, 241, 0.14)", "#A5B4FC", "rgba(99, 102, 241, 0.42)", "#6366F1", True, "Đã ứng tuyển"),
    "INTERVIEW": ("rgba(245, 158, 11, 0.12)", "#FBBF24", "rgba(245, 158, 11, 0.38)", "#F59E0B", True, "Phỏng vấn"),
    "ACCEPTED": ("rgba(16, 185, 129, 0.12)", "#34D399", "rgba(16, 185, 129, 0.40)", "#10B981", True, "Được chấp nhận"),
    "REJECTED": ("rgba(244, 63, 94, 0.10)", "#FB7185", "rgba(244, 63, 94, 0.35)", "#F43F5E", False, "Bị từ chối"),
    # System, AWS & Pipeline states
    "ONLINE": ("rgba(16, 185, 129, 0.10)", "#34D399", "rgba(16, 185, 129, 0.36)", "#10B981", True, "ONLINE"),
    "RUNNING": ("rgba(0, 240, 255, 0.10)", "#00F0FF", "rgba(0, 240, 255, 0.40)", "#00F0FF", True, "RUNNING"),
    "READY": ("rgba(16, 185, 129, 0.10)", "#34D399", "rgba(16, 185, 129, 0.34)", "#10B981", True, "READY"),
    "SUCCEEDED": ("rgba(16, 185, 129, 0.12)", "#34D399", "rgba(16, 185, 129, 0.38)", "#10B981", False, "SUCCEEDED"),
    "SUCCESS": ("rgba(16, 185, 129, 0.12)", "#34D399", "rgba(16, 185, 129, 0.38)", "#10B981", False, "SUCCESS"),
    "CONFIGURED": ("rgba(99, 102, 241, 0.14)", "#A5B4FC", "rgba(99, 102, 241, 0.40)", "#6366F1", False, "CONFIGURED"),
    "PENDING": ("rgba(245, 158, 11, 0.12)", "#FBBF24", "rgba(245, 158, 11, 0.36)", "#F59E0B", True, "PENDING"),
    "SKIPPED": ("rgba(148, 163, 184, 0.10)", "#94A3B8", "rgba(148, 163, 184, 0.25)", "#64748B", False, "SKIPPED"),
    "FAILED": ("rgba(244, 63, 94, 0.12)", "#FB7185", "rgba(244, 63, 94, 0.40)", "#F43F5E", False, "FAILED"),
    "ERROR": ("rgba(244, 63, 94, 0.12)", "#FB7185", "rgba(244, 63, 94, 0.40)", "#F43F5E", True, "ERROR"),
    "LOCKED": ("rgba(244, 63, 94, 0.12)", "#FB7185", "rgba(244, 63, 94, 0.36)", "#F43F5E", False, "LOCKED"),
    "ENABLED": ("rgba(16, 185, 129, 0.10)", "#34D399", "rgba(16, 185, 129, 0.35)", "#10B981", True, "ACTIVE"),
    "DISABLED": ("rgba(148, 163, 184, 0.10)", "#94A3B8", "rgba(148, 163, 184, 0.25)", "#64748B", False, "DISABLED"),
    "UNKNOWN": ("rgba(148, 163, 184, 0.10)", "#94A3B8", "rgba(148, 163, 184, 0.25)", "#64748B", False, "UNKNOWN"),
}


# ============================================================================
# DEEP SPACE HUD GLOBAL STYLESHEET
# ============================================================================

FONT_LINK_HTML = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?'
    'family=Be+Vietnam+Pro:ital,wght@0,400;0,500;0,600;0,700;1,400&'
    'family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">'
)

GLOBAL_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:ital,wght@0,400;0,500;0,600;0,700;1,400&family=JetBrains+Mono:wght@400;500;700&display=swap');

:root {
  --hud-void: #050810;
  --hud-obsidian: #0A0F1C;
  --hud-glass: rgba(10, 15, 28, 0.72);
  --hud-glass-elevated: rgba(14, 21, 38, 0.82);
  --hud-border: rgba(255, 255, 255, 0.08);
  --hud-border-bright: rgba(0, 240, 255, 0.36);
  --hud-cyan: #00F0FF;
  --hud-cyan-soft: rgba(0, 240, 255, 0.10);
  --hud-indigo: #6366F1;
  --hud-indigo-soft: rgba(99, 102, 241, 0.14);
  --hud-text: #F8FAFC;
  --hud-text-sec: #94A3B8;
  --hud-muted: #94A3B8;
  --hud-sans: 'Be Vietnam Pro', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --hud-display: 'Be Vietnam Pro', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --hud-mono: 'JetBrains Mono', 'Be Vietnam Pro', ui-monospace, SFMono-Regular, monospace;
  --hud-radius: 10px;
  --hud-radius-sm: 6px;
}

/* 1. Global Font Override: Force 'Be Vietnam Pro' across all Streamlit UI & Vietnamese text */
html,
body,
.stApp,
[class*="css"],
.stMarkdown,
.stSelectbox,
.stMultiSelect,
.stTextInput,
.stNumberInput,
.stTextArea,
.stRadio,
.stCheckbox,
[data-testid="stAppViewContainer"],
[data-testid="stSidebar"],
[data-testid="stMarkdownContainer"],
[data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] p,
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p,
[data-testid="stSidebarNavItems"] header,
[data-testid="stSidebarNavSeparator"],
[data-testid="stSidebarNavLink"] span,
[data-testid="stTab"] p,
button,
button p,
input,
textarea,
select {
  font-family: var(--hud-sans) !important;
  -webkit-font-smoothing: antialiased !important;
  -moz-osx-font-smoothing: grayscale !important;
  text-rendering: optimizeLegibility !important;
}

/* Keep Streamlit's Material Symbol ligature icons intact with high specificity */
html body .stApp span[data-testid="stIconMaterial"],
html body span[data-testid="stIconMaterial"],
[data-testid="stIconMaterial"],
[class*="material-symbols"] {
  font-family: 'Material Symbols Rounded' !important;
  font-feature-settings: 'liga' 1 !important;
}

html, body, .stApp {
  background-color: var(--hud-void) !important;
  color: var(--hud-text) !important;
}
[data-testid="stAppViewContainer"] {
  background-color: var(--hud-void) !important;
  background-image:
    radial-gradient(ellipse 70% 45% at 15% -5%, rgba(99, 102, 241, 0.13), transparent 60%),
    radial-gradient(ellipse 55% 40% at 88% 0%, rgba(0, 240, 255, 0.09), transparent 58%),
    radial-gradient(rgba(0, 240, 255, 0.065) 1px, transparent 1px),
    linear-gradient(to right, rgba(255, 255, 255, 0.022) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255, 255, 255, 0.022) 1px, transparent 1px) !important;
  background-size: 100% 100%, 100% 100%, 24px 24px, 96px 96px, 96px 96px !important;
  background-attachment: fixed !important;
  color: var(--hud-text) !important;
}

/* 2. Headings & Secondary Subtitles (Crisp Slate-400 #94A3B8, 13.5px–14px, generous line-height) */
h1, h2, h3, h4 {
  font-family: var(--hud-display) !important;
  color: var(--hud-text) !important;
  letter-spacing: -0.015em !important;
  line-height: 1.35 !important;
}
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li {
  color: #E2E8F0;
  font-size: 14.5px;
  line-height: 1.6;
}
[data-testid="stMarkdownContainer"] strong {
  color: var(--hud-text);
}
[data-testid="stMarkdownContainer"] code,
[data-testid="stCode"] code,
pre {
  font-family: var(--hud-mono) !important;
  line-height: 1.45 !important;
  letter-spacing: 0.01em !important;
}
[data-testid="stMarkdownContainer"] code {
  background: rgba(0, 240, 255, 0.08) !important;
  color: var(--hud-cyan) !important;
  border: 1px solid rgba(0, 240, 255, 0.20) !important;
  border-radius: 4px !important;
  padding: 2px 6px !important;
  font-size: 13px !important;
}
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p {
  font-family: var(--hud-sans) !important;
  color: #94A3B8 !important;
  font-size: 13.5px !important;
  font-weight: 400 !important;
  letter-spacing: 0.005em !important;
  line-height: 1.55 !important;
  opacity: 1 !important;
}

/* Hide Default Streamlit Chrome while preserving Sidebar Dock Trigger */
#MainMenu,
footer,
[data-testid="stFooter"],
[data-testid="stMainMenu"],
[data-testid="stToolbarActions"],
[data-testid="stAppDeployButton"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"] {
  display: none !important;
}
[data-testid="stToolbar"] { background: transparent !important; pointer-events: none; }
[data-testid="stHeader"] {
  height: 0 !important; min-height: 0 !important; background: transparent !important;
  pointer-events: none; overflow: visible;
}
[data-testid="stHeader"] button,
[data-testid="stExpandSidebarButton"] {
  pointer-events: auto !important;
}
[data-testid="stExpandSidebarButton"] {
  background: rgba(10, 15, 28, 0.88) !important;
  border: 1px solid rgba(0, 240, 255, 0.35) !important;
  color: var(--hud-cyan) !important;
  border-radius: var(--hud-radius-sm) !important;
  box-shadow: 0 0 16px rgba(0, 240, 255, 0.14) !important;
  margin-top: 0.65rem;
  margin-left: 0.65rem;
}

/* Mathematical Workspace Container */
.block-container {
  max-width: 1540px !important;
  padding: 1.35rem 2.25rem 3rem !important;
}

/* Sleek Floating-Sidebar Command Workspace */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, rgba(8, 12, 24, 0.94) 0%, rgba(5, 8, 16, 0.96) 100%) !important;
  backdrop-filter: blur(22px) !important;
  -webkit-backdrop-filter: blur(22px) !important;
  border-right: 1px solid var(--hud-border) !important;
  box-shadow: 8px 0 32px rgba(0, 0, 0, 0.45) !important;
}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
  background: transparent !important;
}
@media (min-width: 769px) {
  [data-testid="stSidebar"][aria-expanded="true"] {
    min-width: 288px !important;
    max-width: 288px !important;
  }
}
[data-testid="stSidebarNavItems"] header,
[data-testid="stSidebarNavSeparator"] {
  font-family: var(--hud-sans) !important;
  font-size: 12px !important;
  font-weight: 700 !important;
  letter-spacing: 0.06em !important;
  line-height: 1.45 !important;
  text-transform: uppercase !important;
  color: #94A3B8 !important;
}
[data-testid="stSidebarNavLink"] {
  border-radius: var(--hud-radius-sm) !important;
  padding: 0.52rem 0.8rem !important;
  margin: 3px 4px !important;
  border: 1px solid transparent !important;
  color: #CBD5E1 !important;
  transition: all 0.18s cubic-bezier(0.16, 1, 0.3, 1) !important;
}
[data-testid="stSidebarNavLink"] span {
  font-family: var(--hud-sans) !important;
  font-size: 14px !important;
  font-weight: 500 !important;
  line-height: 1.45 !important;
  color: inherit !important;
}
[data-testid="stSidebarNavLink"]:hover {
  background: rgba(255, 255, 255, 0.05) !important;
  border-color: rgba(255, 255, 255, 0.08) !important;
  color: #FFFFFF !important;
}
[data-testid="stSidebarNavLink"][aria-current="page"] {
  background: linear-gradient(90deg, rgba(0, 240, 255, 0.12) 0%, rgba(99, 102, 241, 0.06) 100%) !important;
  border: 1px solid rgba(0, 240, 255, 0.32) !important;
  color: var(--hud-cyan) !important;
  box-shadow: inset 2px 0 0 var(--hud-cyan), 0 0 18px rgba(0, 240, 255, 0.08) !important;
}
[data-testid="stSidebarNavLink"][aria-current="page"] span {
  font-weight: 600 !important;
  color: var(--hud-cyan) !important;
}

/* 3. Vietnamese-Safe Widget Labels & Inputs ("ĐỊA ĐIỂM", "TỪ KHÓA", "CẤP BẬC") */
[data-testid="stWidgetLabel"] p {
  font-family: var(--hud-sans) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  letter-spacing: 0.025em !important;
  line-height: 1.45 !important;
  text-transform: uppercase !important;
  color: #CBD5E1 !important;
}
[data-testid="stTextInputRootElement"],
[data-testid="stNumberInputContainer"],
[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"] > div {
  background-color: rgba(5, 8, 16, 0.78) !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  border-radius: var(--hud-radius-sm) !important;
  color: var(--hud-text) !important;
  transition: border-color 0.18s ease, box-shadow 0.18s ease !important;
}
[data-testid="stTextInputRootElement"] [data-baseweb="input"] {
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
}
[data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stNumberInputContainer"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"] > div:focus-within {
  border-color: var(--hud-cyan) !important;
  box-shadow: 0 0 0 1px rgba(0, 240, 255, 0.35), 0 0 16px rgba(0, 240, 255, 0.14) !important;
}
input, textarea {
  font-family: var(--hud-sans) !important;
  color: var(--hud-text) !important;
  font-size: 14px !important;
  line-height: 1.45 !important;
}
input::placeholder, textarea::placeholder {
  color: #94A3B8 !important;
  opacity: 0.75 !important;
}
[data-baseweb="tag"] {
  font-family: var(--hud-sans) !important;
  background: rgba(0, 240, 255, 0.10) !important;
  border: 1px solid rgba(0, 240, 255, 0.32) !important;
  border-radius: 4px !important;
  color: var(--hud-cyan) !important;
  font-size: 12.5px !important;
  line-height: 1.4 !important;
}
[data-baseweb="tag"] span { color: var(--hud-cyan) !important; }

/* Radio Segmented Command Switcher */
[data-testid="stRadio"] > div[role="radiogroup"] {
  gap: 8px !important;
}

/* Collapse style-only injection block so it takes zero vertical space */
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style) {
  display: none !important;
  margin: 0 !important;
  padding: 0 !important;
}

/* Tabs in Deep Space HUD */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  gap: 8px !important;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08) !important;
}
[data-testid="stTabs"] button[role="tab"] {
  font-family: var(--hud-sans) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  color: #94A3B8 !important;
  padding: 8px 14px !important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  color: #00F0FF !important;
}

/* Translucent Dark Glass Panels + Corner Reticles + Hover Spotlight (Streamlit 1.65 + Legacy) */
[data-testid="stVerticalBlockBorderWrapper"],
[class*="st-key-hud_panel_"],
[class*="st-key-bento_"],
[class*="st-key-saved_card_"],
[class*="st-key-application_card_"],
[class*="st-key-quality_card_"],
[class*="_filter_card"],
.st-key-selected_job_detail_card,
.st-key-identity_node_card,
.st-key-profile_editor_card,
.st-key-user_provision_card,
.st-key-user_list_card,
.st-key-job_table,
[data-testid="stForm"] {
  position: relative;
  background:
    radial-gradient(600px circle at 50% 0%, rgba(0, 240, 255, 0.035), transparent 55%),
    linear-gradient(180deg, rgba(13, 20, 38, 0.78) 0%, rgba(8, 12, 24, 0.88) 100%) !important;
  backdrop-filter: blur(16px) !important;
  -webkit-backdrop-filter: blur(16px) !important;
  border: 1px solid rgba(255, 255, 255, 0.09) !important;
  border-radius: var(--hud-radius) !important;
  padding: 1.25rem 1.35rem !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05) !important;
  transition: border-color 0.22s ease, box-shadow 0.22s ease !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:hover,
[class*="st-key-hud_panel_"]:hover,
[class*="st-key-bento_"]:hover,
[class*="st-key-saved_card_"]:hover,
[class*="st-key-application_card_"]:hover,
[class*="st-key-quality_card_"]:hover,
.st-key-selected_job_detail_card:hover,
.st-key-job_table:hover {
  border-color: rgba(0, 240, 255, 0.28) !important;
  box-shadow: inset 0 1px 0 rgba(0, 240, 255, 0.14), 0 0 28px rgba(0, 240, 255, 0.06) !important;
}
[data-testid="stVerticalBlockBorderWrapper"]::before,
[data-testid="stVerticalBlockBorderWrapper"]::after,
[class*="st-key-hud_panel_"]::before,
[class*="st-key-hud_panel_"]::after,
[class*="st-key-bento_"]::before,
[class*="st-key-bento_"]::after,
.st-key-selected_job_detail_card::before,
.st-key-selected_job_detail_card::after,
.st-key-job_table::before,
.st-key-job_table::after {
  content: "";
  position: absolute;
  width: 8px;
  height: 8px;
  pointer-events: none;
  transition: border-color 0.22s ease;
}
[data-testid="stVerticalBlockBorderWrapper"]::before,
[class*="st-key-hud_panel_"]::before,
[class*="st-key-bento_"]::before,
.st-key-selected_job_detail_card::before,
.st-key-job_table::before {
  top: -1px;
  left: -1px;
  border-top: 1.5px solid rgba(0, 240, 255, 0.50);
  border-left: 1.5px solid rgba(0, 240, 255, 0.50);
  border-top-left-radius: 3px;
}
[data-testid="stVerticalBlockBorderWrapper"]::after,
[class*="st-key-hud_panel_"]::after,
[class*="st-key-bento_"]::after,
.st-key-selected_job_detail_card::after,
.st-key-job_table::after {
  bottom: -1px;
  right: -1px;
  border-bottom: 1.5px solid rgba(99, 102, 241, 0.60);
  border-right: 1.5px solid rgba(99, 102, 241, 0.60);
  border-bottom-right-radius: 3px;
}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stForm"],
[class*="st-key-"] [data-testid="stForm"] {
  background: rgba(5, 8, 16, 0.55) !important;
  border-color: rgba(255, 255, 255, 0.06) !important;
}

[data-testid="stExpander"] {
  background: var(--hud-glass) !important;
  backdrop-filter: blur(14px) !important;
  border: 1px solid var(--hud-border) !important;
  border-radius: var(--hud-radius) !important;
  overflow: hidden !important;
}
[data-testid="stDataFrame"],
[data-testid="stDataEditor"] {
  background: rgba(8, 12, 24, 0.88) !important;
  border: 1px solid rgba(255, 255, 255, 0.09) !important;
  border-radius: var(--hud-radius-sm) !important;
  overflow: hidden !important;
}

/* Dialog Modals in Deep Space Glass */
div[data-testid="stDialog"] div[role="dialog"] {
  background: linear-gradient(180deg, #0D1426 0%, #070B16 100%) !important;
  border: 1px solid rgba(0, 240, 255, 0.30) !important;
  border-radius: 12px !important;
  box-shadow: 0 0 48px rgba(0, 0, 0, 0.75), 0 0 24px rgba(0, 240, 255, 0.10) !important;
}

/* Alerts & Notifications */
[data-testid="stAlert"] {
  background: rgba(10, 15, 28, 0.82) !important;
  border: 1px solid rgba(255, 255, 255, 0.10) !important;
  border-radius: var(--hud-radius-sm) !important;
}

/* Cybernetic Command Buttons: Be Vietnam Pro for crisp Vietnamese CTA labels */
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(135deg, rgba(0, 240, 255, 0.18) 0%, rgba(99, 102, 241, 0.28) 100%) !important;
  border: 1px solid rgba(0, 240, 255, 0.55) !important;
  color: #ECFEFF !important;
  border-radius: var(--hud-radius-sm) !important;
  font-family: var(--hud-sans) !important;
  font-size: 13.5px !important;
  font-weight: 600 !important;
  letter-spacing: 0.015em !important;
  line-height: 1.45 !important;
  box-shadow: 0 0 18px rgba(0, 240, 255, 0.12), inset 0 1px 0 rgba(255, 255, 255, 0.14) !important;
  transition: all 0.18s ease !important;
}
[data-testid="stBaseButton-primary"] p,
[data-testid="stBaseButton-primaryFormSubmit"] p {
  color: #ECFEFF !important;
  font-family: var(--hud-sans) !important;
  font-size: 13.5px !important;
  font-weight: 600 !important;
  line-height: 1.45 !important;
}
[data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: linear-gradient(135deg, rgba(0, 240, 255, 0.28) 0%, rgba(99, 102, 241, 0.38) 100%) !important;
  border-color: var(--hud-cyan) !important;
  box-shadow: 0 0 24px rgba(0, 240, 255, 0.26) !important;
}

[data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stLinkButton"] a,
[data-testid="stDownloadButton"] button {
  background: rgba(15, 23, 42, 0.65) !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  color: #E2E8F0 !important;
  border-radius: var(--hud-radius-sm) !important;
  font-family: var(--hud-sans) !important;
  font-size: 13.5px !important;
  font-weight: 500 !important;
  line-height: 1.45 !important;
  transition: all 0.18s ease !important;
}
[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stLinkButton"] a:hover,
[data-testid="stDownloadButton"] button:hover {
  background: rgba(0, 240, 255, 0.07) !important;
  border-color: rgba(0, 240, 255, 0.38) !important;
  color: var(--hud-cyan) !important;
}

/* Destructive / Danger Telemetry Actions */
[class*="st-key-danger_"] button,
.st-key-delete_job_start button,
.st-key-confirm_delete_job [data-testid*="FormSubmit"],
.st-key-btn_cleanup_expired_jobs button,
.st-key-confirm_hide_expired_btn button,
.st-key-btn_stop_crawl button {
  background: linear-gradient(135deg, rgba(244, 63, 94, 0.20) 0%, rgba(190, 18, 60, 0.30) 100%) !important;
  border: 1px solid rgba(244, 63, 94, 0.60) !important;
  color: #FFE4E6 !important;
  box-shadow: 0 0 18px rgba(244, 63, 94, 0.14) !important;
}
[class*="st-key-danger_"] button p,
.st-key-delete_job_start button p,
.st-key-confirm_delete_job [data-testid*="FormSubmit"] p,
.st-key-btn_cleanup_expired_jobs button p,
.st-key-confirm_hide_expired_btn button p,
.st-key-btn_stop_crawl button p {
  color: #FFE4E6 !important;
}
[class*="st-key-danger_"]:hover button,
.st-key-delete_job_start:hover button,
.st-key-btn_cleanup_expired_jobs:hover button {
  border-color: #FB7185 !important;
  box-shadow: 0 0 24px rgba(244, 63, 94, 0.28) !important;
}

/* Laser Progress Bars & Hairline Dividers */
[data-testid="stProgress"] > div > div {
  background-color: rgba(255, 255, 255, 0.06) !important;
  border-radius: 2px !important;
  height: 6px !important;
}
[data-testid="stProgress"] > div > div > div {
  background: linear-gradient(90deg, #6366F1 0%, #00F0FF 100%) !important;
  box-shadow: 0 0 12px rgba(0, 240, 255, 0.5) !important;
  border-radius: 2px !important;
}
hr {
  border-color: rgba(255, 255, 255, 0.07) !important;
  margin: 1.35rem 0 !important;
}

/* ============================================================================
   HUD COMMAND-CENTER COMPONENT CLASSES
   ============================================================================ */

@keyframes hud-pulse {
  0%, 100% { transform: scale(1); opacity: 1; box-shadow: 0 0 0 0 currentColor; }
  50% { transform: scale(1.15); opacity: 0.78; box-shadow: 0 0 10px 2px currentColor; }
}
@media (prefers-reduced-motion: reduce) {
  .hud-pulse-dot { animation: none !important; }
}

/* 1. Mission Control Hero HUD */
.hud-hero {
  position: relative;
  display: flex;
  justify-content: space-between;
  align-items: stretch;
  gap: 24px;
  font-family: var(--hud-sans);
  background:
    radial-gradient(520px circle at 85% 20%, rgba(0, 240, 255, 0.12), transparent 60%),
    radial-gradient(480px circle at 10% 90%, rgba(99, 102, 241, 0.16), transparent 60%),
    linear-gradient(135deg, rgba(12, 18, 34, 0.92) 0%, rgba(7, 11, 22, 0.95) 100%);
  backdrop-filter: blur(20px);
  border: 1px solid rgba(0, 240, 255, 0.22);
  border-radius: var(--hud-radius);
  padding: 20px 26px;
  margin-bottom: 22px;
  overflow: hidden;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08), 0 12px 36px rgba(0, 0, 0, 0.45);
}
.hud-hero::before {
  content: "";
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, #00F0FF, #6366F1, transparent);
  opacity: 0.75;
}
.hud-corner-tl, .hud-corner-tr, .hud-corner-bl, .hud-corner-br {
  position: absolute;
  width: 10px;
  height: 10px;
  pointer-events: none;
}
.hud-corner-tl { top: 6px; left: 6px; border-top: 1.5px solid #00F0FF; border-left: 1.5px solid #00F0FF; }
.hud-corner-tr { top: 6px; right: 6px; border-top: 1.5px solid rgba(255,255,255,0.28); border-right: 1.5px solid rgba(255,255,255,0.28); }
.hud-corner-bl { bottom: 6px; left: 6px; border-bottom: 1.5px solid rgba(255,255,255,0.28); border-left: 1.5px solid rgba(255,255,255,0.28); }
.hud-corner-br { bottom: 6px; right: 6px; border-bottom: 1.5px solid #6366F1; border-right: 1.5px solid #6366F1; }

.hud-hero-left {
  display: flex;
  align-items: flex-start;
  gap: 18px;
  min-width: 0;
}
.hud-emblem {
  width: 46px;
  height: 46px;
  border-radius: 8px;
  background: linear-gradient(135deg, rgba(0, 240, 255, 0.14), rgba(99, 102, 241, 0.18));
  border: 1px solid rgba(0, 240, 255, 0.40);
  color: var(--hud-cyan);
  display: grid;
  place-items: center;
  flex-shrink: 0;
  box-shadow: 0 0 20px rgba(0, 240, 255, 0.15);
}
.hud-telemetry-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}
.hud-uplink-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-family: var(--hud-mono) !important;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
  line-height: 1.4;
  text-transform: uppercase;
  color: var(--hud-cyan);
  background: rgba(0, 240, 255, 0.08);
  border: 1px solid rgba(0, 240, 255, 0.28);
  border-radius: 999px;
  padding: 3px 10px;
}
.hud-coord {
  font-family: var(--hud-mono) !important;
  font-size: 12px;
  letter-spacing: 0.05em;
  line-height: 1.4;
  color: #94A3B8;
}
.hud-hero-title {
  font-family: var(--hud-display) !important;
  font-size: clamp(1.38rem, 1.9vw, 1.8rem);
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.3;
  color: #FFFFFF;
  margin: 0;
}
.hud-hero-sub {
  font-family: var(--hud-sans) !important;
  font-size: 14px;
  color: #CBD5E1;
  margin-top: 6px;
  line-height: 1.55;
}
.hud-hero-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.hud-chip {
  font-family: var(--hud-mono) !important;
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 0.03em;
  line-height: 1.4;
  color: #CBD5E1;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 4px;
  padding: 3px 10px;
}
.hud-clock-module {
  min-width: 234px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: flex-end;
  padding: 12px 16px;
  border-radius: 8px;
  background: rgba(5, 8, 16, 0.65);
  border: 1px solid rgba(255, 255, 255, 0.10);
  flex-shrink: 0;
}
.hud-clock-Zone {
  font-family: var(--hud-mono) !important;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.08em;
  line-height: 1.4;
  color: var(--hud-cyan);
  text-transform: uppercase;
  margin-bottom: 4px;
}
.hud-clock-digits {
  font-family: var(--hud-mono) !important;
  font-size: 1.6rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  line-height: 1.3;
  color: #FFFFFF;
  font-variant-numeric: tabular-nums;
  text-shadow: 0 0 16px rgba(0, 240, 255, 0.28);
}
.hud-clock-date {
  font-family: var(--hud-sans) !important;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
  color: #94A3B8;
  margin-top: 4px;
}

/* 2. HUD Telemetry KPI Module: Be Vietnam Pro label + JetBrains Mono numeric value */
.hud-kpi {
  position: relative;
  background:
    radial-gradient(280px circle at 85% 0%, rgba(0, 240, 255, 0.07), transparent 65%),
    linear-gradient(180deg, rgba(13, 20, 38, 0.78) 0%, rgba(7, 11, 22, 0.88) 100%);
  backdrop-filter: blur(14px);
  border: 1px solid var(--hud-border);
  border-radius: var(--hud-radius);
  padding: 16px 18px;
  min-height: 132px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  overflow: hidden;
  transition: transform 0.18s ease, border-color 0.2s ease, box-shadow 0.2s ease;
  margin-bottom: 12px;
}
.hud-kpi:hover {
  transform: translateY(-1px);
  border-color: rgba(0, 240, 255, 0.36);
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.45), 0 0 22px rgba(0, 240, 255, 0.08);
}
.hud-kpi::before {
  content: "";
  position: absolute;
  top: 0; left: 0;
  width: 36px; height: 2px;
  background: var(--hud-cyan);
  box-shadow: 0 0 10px var(--hud-cyan);
}
.hud-kpi[data-accent="indigo"]::before,
.hud-kpi[data-accent="slate"]::before { background: var(--hud-indigo); box-shadow: 0 0 10px var(--hud-indigo); }
.hud-kpi[data-accent="emerald"]::before { background: #10B981; box-shadow: 0 0 10px #10B981; }
.hud-kpi[data-accent="amber"]::before { background: #F59E0B; box-shadow: 0 0 10px #F59E0B; }
.hud-kpi[data-accent="rose"]::before { background: #F43F5E; box-shadow: 0 0 10px #F43F5E; }

.hud-kpi::after {
  content: "+";
  position: absolute;
  top: 8px;
  right: 10px;
  font-family: var(--hud-mono) !important;
  font-size: 10px;
  color: rgba(255, 255, 255, 0.20);
  pointer-events: none;
}

.hud-kpi-head {
  display: flex;
  align-items: center;
  gap: 9px;
}
.hud-kpi-icon {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  background: rgba(0, 240, 255, 0.08);
  border: 1px solid rgba(0, 240, 255, 0.22);
  color: var(--hud-cyan);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.hud-kpi[data-accent="emerald"] .hud-kpi-icon { color: #34D399; background: rgba(16,185,129,0.10); border-color: rgba(16,185,129,0.28); }
.hud-kpi[data-accent="amber"] .hud-kpi-icon { color: #FBBF24; background: rgba(245,158,11,0.10); border-color: rgba(245,158,11,0.28); }
.hud-kpi[data-accent="rose"] .hud-kpi-icon { color: #FB7185; background: rgba(244,63,94,0.10); border-color: rgba(244,63,94,0.28); }
.hud-kpi[data-accent="slate"] .hud-kpi-icon,
.hud-kpi[data-accent="indigo"] .hud-kpi-icon { color: #A5B4FC; background: rgba(99,102,241,0.12); border-color: rgba(99,102,241,0.30); }

.hud-kpi-label {
  font-family: var(--hud-sans) !important;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.025em;
  line-height: 1.45;
  text-transform: uppercase;
  color: #CBD5E1;
}
.hud-kpi-value {
  font-family: var(--hud-mono) !important;
  font-size: clamp(1.55rem, 1.85vw, 1.92rem);
  font-weight: 700;
  color: #FFFFFF;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
  margin: 10px 0 6px;
  line-height: 1.35;
}
.hud-kpi-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.hud-delta {
  font-family: var(--hud-mono) !important;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
  letter-spacing: 0.015em;
  padding: 2px 8px;
  border-radius: 4px;
}
.hud-delta[data-tone="positive"] { background: rgba(16, 185, 129, 0.12); color: #34D399; border: 1px solid rgba(16, 185, 129, 0.32); }
.hud-delta[data-tone="negative"] { background: rgba(244, 63, 94, 0.12); color: #FB7185; border: 1px solid rgba(244, 63, 94, 0.32); }
.hud-delta[data-tone="warning"] { background: rgba(245, 158, 11, 0.12); color: #FBBF24; border: 1px solid rgba(245, 158, 11, 0.32); }
.hud-delta[data-tone="neutral"] { background: rgba(148, 163, 184, 0.12); color: #CBD5E1; border: 1px solid rgba(255, 255, 255, 0.12); }
.hud-kpi-caption {
  font-family: var(--hud-sans) !important;
  font-size: 13px;
  line-height: 1.45;
  color: #94A3B8;
}

/* 3. Command Panel Section Header */
.hud-section {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin: 4px 0 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.hud-section-title-row {
  display: flex;
  align-items: center;
  gap: 9px;
}
.hud-section-icon {
  color: var(--hud-cyan);
  display: inline-flex;
  align-items: center;
}
.hud-section-title {
  font-family: var(--hud-display) !important;
  font-size: 1.06rem !important;
  font-weight: 700 !important;
  letter-spacing: -0.01em !important;
  line-height: 1.4 !important;
  color: var(--hud-text) !important;
  margin: 0 !important;
  padding: 0 !important;
}
.hud-section-sub {
  font-family: var(--hud-sans) !important;
  font-size: 13.5px !important;
  color: #94A3B8 !important;
  margin: 4px 0 0 !important;
  line-height: 1.5 !important;
}
.hud-section-badge {
  font-family: var(--hud-mono) !important;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.03em;
  line-height: 1.4;
  text-transform: uppercase;
  color: var(--hud-cyan);
  background: rgba(0, 240, 255, 0.08);
  border: 1px solid rgba(0, 240, 255, 0.28);
  border-radius: 4px;
  padding: 3px 10px;
  white-space: nowrap;
}

/* 4. Pulsing Telemetry Status Pill */
.hud-badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-family: var(--hud-mono) !important;
  font-weight: 600;
  letter-spacing: 0.03em;
  line-height: 1.4;
  text-transform: uppercase;
  border-radius: 999px;
  white-space: nowrap;
}
.hud-badge-sm { font-size: 11.5px; padding: 3px 10px; }
.hud-badge-md { font-size: 12px; padding: 4px 12px; }
.hud-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.hud-pulse-dot {
  animation: hud-pulse 2.2s ease-in-out infinite;
}

/* 5. Futuristic Dossier Job Card (Account & Inspector Panels) */
.hud-job {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  padding-bottom: 12px;
  margin-bottom: 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.hud-job-main { min-width: 0; flex: 1; }
.hud-job-title {
  font-family: var(--hud-display) !important;
  font-size: 1.04rem;
  font-weight: 600;
  color: #FFFFFF;
  margin: 0 0 6px;
  line-height: 1.4;
}
.hud-job-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-family: var(--hud-sans) !important;
  font-size: 13.5px;
  line-height: 1.45;
  color: #94A3B8;
}
.hud-job-meta-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.hud-job-company {
  color: #E2E8F0;
  font-weight: 600;
}
.hud-job-pills {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
}
.hud-salary-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-family: var(--hud-mono) !important;
  font-size: 12.5px;
  font-weight: 700;
  line-height: 1.4;
  color: #00F0FF;
  background: rgba(0, 240, 255, 0.10);
  border: 1px solid rgba(0, 240, 255, 0.35);
  border-radius: 4px;
  padding: 3px 10px;
}
.hud-skill-tag {
  font-family: var(--hud-mono) !important;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.4;
  color: #C7D2FE;
  background: rgba(99, 102, 241, 0.14);
  border: 1px solid rgba(99, 102, 241, 0.34);
  border-radius: 4px;
  padding: 2px 9px;
}
.hud-job-aside {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
  flex-shrink: 0;
}
.hud-job-time {
  font-family: var(--hud-mono) !important;
  font-size: 12px;
  line-height: 1.4;
  color: #94A3B8;
}
.hud-job-notice {
  font-family: var(--hud-sans) !important;
  font-size: 13px;
  line-height: 1.5;
  color: #FBBF24;
  background: rgba(245, 158, 11, 0.08);
  border: 1px solid rgba(245, 158, 11, 0.28);
  border-radius: 4px;
  padding: 6px 10px;
  margin-top: 9px;
}

/* 6. Scientific Telemetry Integrity Bar & AWS Node Card */
.hud-quality {
  position: relative;
  background: var(--hud-glass);
  backdrop-filter: blur(14px);
  border: 1px solid var(--hud-border);
  border-radius: var(--hud-radius);
  padding: 16px 18px;
  margin-bottom: 12px;
}
.hud-quality-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 9px;
}
.hud-quality-title {
  font-family: var(--hud-display) !important;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.45;
  color: var(--hud-text);
}
.hud-quality-score {
  font-family: var(--hud-mono) !important;
  font-size: 13.5px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--hud-cyan);
}
.hud-quality-track {
  width: 100%;
  height: 6px;
  background: rgba(255, 255, 255, 0.06);
  border-radius: 2px;
  overflow: hidden;
}
.hud-quality-fill {
  height: 100%;
  background: linear-gradient(90deg, #6366F1 0%, #00F0FF 100%);
  box-shadow: 0 0 10px rgba(0, 240, 255, 0.45);
}
.hud-quality-fill[data-tone="warning"] {
  background: linear-gradient(90deg, #D97706 0%, #FBBF24 100%);
  box-shadow: 0 0 10px rgba(245, 158, 11, 0.35);
}
.hud-quality-sub {
  font-family: var(--hud-sans) !important;
  font-size: 13px;
  line-height: 1.5;
  color: #94A3B8;
  margin-top: 8px;
}

.hud-node-card {
  position: relative;
  background: var(--hud-glass);
  backdrop-filter: blur(14px);
  border: 1px solid var(--hud-border);
  border-radius: var(--hud-radius);
  padding: 15px 17px;
  height: 100%;
  transition: border-color 0.2s ease;
}
.hud-node-card:hover { border-color: rgba(0, 240, 255, 0.32); }
.hud-node-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.hud-node-name {
  font-family: var(--hud-mono) !important;
  font-size: 13.5px;
  font-weight: 700;
  line-height: 1.4;
  color: #FFFFFF;
}
.hud-node-desc {
  font-family: var(--hud-sans) !important;
  font-size: 13.5px;
  color: #94A3B8;
  line-height: 1.5;
}

/* Telemetry Footer Strip */
.hud-footer, .ds-footer {
  font-family: var(--hud-mono) !important;
  color: #94A3B8;
  font-size: 12.5px;
  line-height: 1.45;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  padding: 18px 0 4px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  margin-top: 26px;
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

.st-key-profile_card, .st-key-user_create_card, .st-key-user_list_card {
  max-width: 840px;
  margin-left: auto;
  margin-right: auto;
}
[data-testid="stSidebar"] .st-key-auth_panel {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

@media (max-width: 768px) {
  .block-container { padding: 1rem 1rem 2.25rem !important; }
  .hud-hero { flex-direction: column; padding: 16px; }
  .hud-clock-module { width: 100%; align-items: flex-start; }
  .hud-job { flex-direction: column; }
  .hud-job-aside { align-items: flex-start; }
}
"""


def apply_global_styles() -> None:
    """Inject Vietnamese-optimized Google Fonts ('Be Vietnam Pro' & 'JetBrains Mono') and HUD CSS."""
    st.markdown(f"{FONT_LINK_HTML}<style>{GLOBAL_CSS}</style>", unsafe_allow_html=True)


# ============================================================================
# HUD COMMAND-CENTER COMPONENTS
# ============================================================================

def render_hero_banner(
    title: str = "Vietnam IT Job Market Analytics",
    subtitle: str = "Hệ thống phân tích dữ liệu thời gian thực về xu hướng tuyển dụng, kỹ năng công nghệ và thị trường nhân lực CNTT Việt Nam.",
    eyebrow: str = "TELEMETRY ONLINE // AP-SOUTHEAST-1",
    tags: Sequence[str] | None = None,
    icon: str = "radar",
    show_vn_clock: bool = False,
    right_badge: str = "",
) -> None:
    """Render the Palantir/SpaceX-inspired HUD Command Header with corner reticles and atomic UTC+7 clock."""
    svg = lucide_svg(icon, size=22)
    tags_html = ""
    if tags:
        chips = "".join(f'<span class="hud-chip">[{escape(str(t))}]</span>' for t in tags if str(t).strip())
        if chips:
            tags_html = f'<div class="hud-hero-tags">{chips}</div>'
    sub_html = f'<div class="hud-hero-sub">{escape(subtitle)}</div>' if subtitle else ""

    corners = (
        '<span class="hud-corner-tl"></span><span class="hud-corner-tr"></span>'
        '<span class="hud-corner-bl"></span><span class="hud-corner-br"></span>'
    )

    if show_vn_clock:
        st.html(
            textwrap.dedent(
                f"""\
                <header class="hud-hero">
                  {corners}
                  <div class="hud-hero-left">
                    <div class="hud-emblem">{svg}</div>
                    <div>
                      <div class="hud-telemetry-bar">
                        <span class="hud-uplink-pill">
                          <span class="hud-dot hud-pulse-dot" style="background:#00F0FF;color:#00F0FF;"></span>
                          {escape(eyebrow)}
                        </span>
                        <span class="hud-coord">SYS.NODE // VN-IT-ANALYTICS-V4</span>
                      </div>
                      <h1 class="hud-hero-title">{escape(title)}</h1>
                      {sub_html}
                      {tags_html}
                    </div>
                  </div>
                  <div class="hud-clock-module" id="hud-vn-clock">
                    <span class="hud-clock-Zone">ICT // UTC+07:00 · HCMC</span>
                    <time class="hud-clock-digits" aria-label="Giờ Việt Nam">--:--:--</time>
                    <div class="hud-clock-date">ĐANG ĐỒNG BỘ...</div>
                  </div>
                </header>
                <script>
                (() => {{
                    const root = document.getElementById('hud-vn-clock');
                    if (!root) return;
                    clearInterval(window.__vnHudClockTimer);
                    const zone = 'Asia/Ho_Chi_Minh';
                    const clock = new Intl.DateTimeFormat('en-GB', {{
                        timeZone: zone, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
                    }});
                    const calendar = new Intl.DateTimeFormat('vi-VN', {{
                        timeZone: zone, weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric'
                    }});
                    function tick() {{
                        if (!root.isConnected) {{ clearInterval(window.__vnHudClockTimer); return; }}
                        const now = new Date();
                        root.querySelector('time').textContent = clock.format(now);
                        root.querySelector('.hud-clock-date').textContent = calendar.format(now).toUpperCase();
                    }}
                    tick();
                    window.__vnHudClockTimer = setInterval(tick, 1000);
                }})();
                </script>"""
            ),
            unsafe_allow_javascript=True,
        )
        return

    aside_html = (
        f'<div class="hud-clock-module"><span class="hud-clock-Zone">STATUS</span>'
        f'<span class="hud-chip">{escape(right_badge)}</span></div>'
        if right_badge
        else ""
    )
    st.markdown(
        f'<div class="hud-hero">{corners}'
        f'<div class="hud-hero-left"><div class="hud-emblem">{svg}</div>'
        f'<div><div class="hud-telemetry-bar"><span class="hud-uplink-pill">'
        f'<span class="hud-dot hud-pulse-dot" style="background:#00F0FF;color:#00F0FF;"></span>'
        f'{escape(eyebrow)}</span></div>'
        f'<div class="hud-hero-title">{escape(title)}</div>{sub_html}{tags_html}</div></div>'
        f'{aside_html}</div>',
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str | int | float,
    delta: str | None = None,
    delta_tone: str = "neutral",
    icon: str = "activity",
    caption: str = "",
    accent: str = "cyan",
) -> None:
    """Render a HUD glassmorphic KPI module with JetBrains Mono numbers and Lucide vector icon."""
    tone = delta_tone if delta_tone in ("positive", "negative", "warning", "neutral") else "neutral"
    accent_map = {"blue": "cyan", "cyan": "cyan", "indigo": "indigo", "emerald": "emerald", "amber": "amber", "rose": "rose", "slate": "slate"}
    accent_key = accent_map.get(accent, "cyan")
    icon_colors = {"cyan": "#00F0FF", "indigo": "#A5B4FC", "slate": "#A5B4FC", "emerald": "#34D399", "amber": "#FBBF24", "rose": "#FB7185"}
    icon_html = f'<span class="hud-kpi-icon">{lucide_svg(icon, 15, color=icon_colors[accent_key])}</span>' if icon else ""

    foot_parts = []
    if delta:
        foot_parts.append(f'<span class="hud-delta" data-tone="{tone}">{escape(str(delta))}</span>')
    if caption:
        foot_parts.append(f'<span class="hud-kpi-caption">{escape(str(caption))}</span>')
    foot_html = f'<div class="hud-kpi-foot">{"".join(foot_parts)}</div>' if foot_parts else ""

    st.markdown(
        f'<div class="hud-kpi" data-accent="{accent_key}">'
        f'<div class="hud-kpi-head">{icon_html}<span class="hud-kpi-label">{escape(str(label))}</span></div>'
        f'<div class="hud-kpi-value">{escape(str(value))}</div>'
        f'{foot_html}</div>',
        unsafe_allow_html=True,
    )


def render_section_header(
    title: str,
    subtitle: str = "",
    badge: str = "",
    icon: str = "layers",
) -> None:
    """Render a technical HUD section header with minimalist Lucide vector icon and monospace tag."""
    icon_html = f'<span class="hud-section-icon">{lucide_svg(icon, 16, color="#00F0FF")}</span>' if icon else ""
    sub_html = f'<p class="hud-section-sub">{escape(subtitle)}</p>' if subtitle else ""
    badge_html = f'<span class="hud-section-badge">{escape(badge)}</span>' if badge else ""
    st.markdown(
        f'<div class="hud-section"><div>'
        f'<div class="hud-section-title-row">{icon_html}<h3 class="hud-section-title">{escape(title)}</h3></div>'
        f'{sub_html}</div>{badge_html}</div>',
        unsafe_allow_html=True,
    )


def status_badge_html(status: str, label_text: str | None = None, size: str = "md") -> str:
    """Return HTML string for a monospace HUD status pill with animated pulsing LED indicator."""
    code = str(status or "UNKNOWN").strip().upper()
    bg, fg, border, dot, pulse, default_label = STATUS_THEMES.get(code, STATUS_THEMES["UNKNOWN"])
    display = label_text if label_text is not None else default_label
    size_cls = "hud-badge-sm" if size == "sm" else "hud-badge-md"
    pulse_cls = " hud-pulse-dot" if pulse else ""
    return (
        f'<span class="hud-badge {size_cls}" '
        f'style="background:{bg};color:{fg};border:1px solid {border};">'
        f'<span class="hud-dot{pulse_cls}" style="background:{dot};color:{dot};"></span>'
        f"{escape(str(display))}</span>"
    )


def render_status_badge(
    status: str,
    label_text: str | None = None,
    size: str = "md",
    as_html: bool = False,
) -> str | None:
    """Render (or return HTML when as_html=True) a HUD pulsing status pill."""
    html = status_badge_html(status, label_text=label_text, size=size)
    if as_html:
        return html
    st.markdown(html, unsafe_allow_html=True)
    return None


def render_job_card(
    title: str,
    company: str = "",
    location: str = "",
    level: str = "",
    salary_text: str = "",
    skills: Iterable[str] | None = None,
    status: str | None = None,
    status_label: str | None = None,
    timestamp_text: str = "",
    notice_text: str = "",
) -> None:
    """Render a high-tech horizontal Dossier Job Card with Lucide vectors and monospace pills."""
    meta_items = []
    if company:
        meta_items.append(
            f'<span class="hud-job-meta-item hud-job-company">{lucide_svg("building", 13, color="#00F0FF")} {escape(company)}</span>'
        )
    if location:
        meta_items.append(
            f'<span class="hud-job-meta-item">{lucide_svg("map_pin", 13, color="#94A3B8")} {escape(location)}</span>'
        )
    if level:
        meta_items.append(
            f'<span class="hud-job-meta-item">{lucide_svg("layers", 13, color="#A5B4FC")} {escape(level)}</span>'
        )
    meta_html = f'<div class="hud-job-meta">{"".join(meta_items)}</div>' if meta_items else ""

    pills = []
    if salary_text and str(salary_text).strip():
        pills.append(
            f'<span class="hud-salary-tag">{lucide_svg("dollar", 12, color="#00F0FF")} {escape(str(salary_text).strip())}</span>'
        )
    if skills:
        for skill in list(skills)[:8]:
            text = str(skill).strip()
            if text:
                pills.append(f'<span class="hud-skill-tag">{escape(text)}</span>')
    pills_html = f'<div class="hud-job-pills">{"".join(pills)}</div>' if pills else ""

    notice_html = f'<div class="hud-job-notice">{escape(notice_text)}</div>' if notice_text else ""

    aside_parts = []
    if status:
        aside_parts.append(status_badge_html(status, label_text=status_label))
    if timestamp_text:
        aside_parts.append(f'<span class="hud-job-time">{escape(timestamp_text)}</span>')
    aside_html = f'<div class="hud-job-aside">{"".join(aside_parts)}</div>' if aside_parts else ""

    st.markdown(
        f'<div class="hud-job"><div class="hud-job-main">'
        f'<div class="hud-job-title">{escape(title or "UNSPECIFIED ROLE")}</div>'
        f'{meta_html}{pills_html}{notice_html}</div>{aside_html}</div>',
        unsafe_allow_html=True,
    )


def render_quality_bar(
    title: str,
    clean_count: int,
    total_count: int,
    subtitle: str = "",
) -> None:
    """Render a laser-illuminated scientific data-integrity gauge bar."""
    total = max(0, int(total_count))
    clean = max(0, min(total, int(clean_count)))
    pct = (clean / total * 100.0) if total > 0 else 100.0
    tone = "cyan" if pct >= 80 else "warning"
    sub_html = f'<div class="hud-quality-sub">{escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f'<div class="hud-quality"><div class="hud-quality-head">'
        f'<span class="hud-quality-title">{escape(title)}</span>'
        f'<span class="hud-quality-score">{pct:.1f}% // {clean:,} OF {total:,}</span></div>'
        f'<div class="hud-quality-track"><div class="hud-quality-fill" data-tone="{tone}" style="width:{pct:.2f}%;"></div></div>'
        f'{sub_html}</div>',
        unsafe_allow_html=True,
    )


def render_health_card(service_name: str, purpose: str, status: str, status_label: str | None = None) -> None:
    """Render an AWS infrastructure telemetry node card with pulsing status LED."""
    badge = status_badge_html(status, label_text=status_label, size="sm")
    st.markdown(
        f'<div class="hud-node-card"><div class="hud-node-top">'
        f'<span class="hud-node-name">{escape(service_name)}</span>{badge}</div>'
        f'<div class="hud-node-desc">{escape(purpose)}</div></div>',
        unsafe_allow_html=True,
    )


def apply_chart_style(fig, height: int = 335):
    """Apply Deep Space Plotly styling with Vietnamese-safe Be Vietnam Pro labels & crisp Slate-400 contrast."""
    fig.update_layout(
        template="plotly_dark",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=24, t=12, b=12),
        font=dict(
            family="Be Vietnam Pro, -apple-system, Segoe UI, sans-serif",
            color="#94A3B8",
            size=12.5,
        ),
        colorway=CHART_PALETTE,
        showlegend=False,
        hoverlabel=dict(
            bgcolor="#0A0F1C",
            bordercolor="rgba(0, 240, 255, 0.45)",
            font=dict(family="Be Vietnam Pro, sans-serif", color="#F8FAFC", size=13),
        ),
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor="rgba(255, 255, 255, 0.06)",
        zeroline=False,
        showline=True,
        linecolor="rgba(255, 255, 255, 0.10)",
        automargin=True,
        tickfont=dict(family="Be Vietnam Pro, JetBrains Mono, sans-serif", color="#94A3B8", size=12),
        nticks=5,
    )
    fig.update_yaxes(
        showgrid=False,
        zeroline=False,
        showline=False,
        automargin=True,
        tickfont=dict(family="Be Vietnam Pro, sans-serif", color="#E2E8F0", size=12.5),
    )
    return fig


def wrap_chart_labels(values: Iterable[str], width: int = 26) -> list[str]:
    """Wrap tick text cleanly without mutating underlying category keys."""
    return [
        "<br>".join(
            escape(part)
            for part in textwrap.wrap(
                str(value),
                width=width,
                break_long_words=False,
                break_on_hyphens=False,
            )
        )
        for value in values
    ]
