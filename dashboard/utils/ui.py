"""Clean, Modern Light BI Design System for Vietnam IT Job Market Dashboard."""
from __future__ import annotations

import base64
from html import escape
import textwrap
from typing import Iterable, Sequence

import streamlit as st

# ============================================================================
# DESIGN TOKENS & COLOR PALETTE
# ============================================================================

TOKENS = {
    "primary": "#2563EB",
    "bg_canvas": "#F4F6F9",
    "bg_card": "#FFFFFF",
    "bg_subtle": "#F8FAFC",
    "border": "#E5E7EB",
    "border_strong": "#D1D5DB",
    "blue": "#2563EB",
    "indigo": "#4F46E5",
    "sky": "#0284C7",
    "teal": "#0D9488",
    "emerald": "#059669",
    "amber": "#D97706",
    "rose": "#E11D48",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
}

CHART_PALETTE = [
    "#2563EB",  # Blue
    "#0EA5E9",  # Sky
    "#10B981",  # Emerald
    "#6366F1",  # Indigo
    "#F59E0B",  # Amber
    "#8B5CF6",  # Violet
    "#94A3B8",  # Slate
]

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
    "filter": '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>',
    "list": '<line x1="8" x2="21" y1="6" y2="6"/><line x1="8" x2="21" y1="12" y2="12"/><line x1="8" x2="21" y1="18" y2="18"/><line x1="3" x2="3.01" y1="6" y2="6"/><line x1="3" x2="3.01" y1="12" y2="12"/><line x1="3" x2="3.01" y1="18" y2="18"/>',
}

_ICON_ALIASES: dict[str, str] = {
    "⚡": "zap",
    "💼": "briefcase",
    "🏢": "building",
    "🏛️": "building",
    "💰": "dollar",
    "💵": "dollar",
    "🧩": "cpu",
    "📈": "activity",
    "🖥️": "list",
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
    "terminal": "list",
}


def lucide_svg(name: str = "briefcase", size: int = 16, color: str = "#2563EB") -> str:
    """Return a sanitizer-safe base64 SVG <img> tag for crisp vector icons."""
    key = _ICON_ALIASES.get(name, name)
    inner = _LUCIDE_PATHS.get(key, _LUCIDE_PATHS["briefcase"])
    raw_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>'
    )
    b64 = base64.b64encode(raw_svg.encode("utf-8")).decode("ascii")
    return (
        f'<img src="data:image/svg+xml;base64,{b64}" width="{size}" height="{size}" '
        f'alt="" style="display:inline-block;vertical-align:middle;flex-shrink:0;" />'
    )


STATUS_THEMES: dict[str, tuple[str, str, str, str, bool, str]] = {
    "ACTIVE": ("#ECFDF5", "#047857", "#A7F3D0", "#10B981", False, "Đang hoạt động"),
    "EXPIRED": ("#FFFBEB", "#B45309", "#FDE68A", "#F59E0B", False, "Hết hạn"),
    "DELETED": ("#FFF1F2", "#BE123C", "#FECDD3", "#F43F5E", False, "Đã xóa"),
    "NEW": ("#EFF6FF", "#1D4ED8", "#BFDBFE", "#2563EB", False, "Mới"),
    "UPDATED": ("#EEF2FF", "#4338CA", "#C7D2FE", "#4F46E5", False, "Đã cập nhật"),
    "SAVED": ("#EFF6FF", "#1D4ED8", "#BFDBFE", "#2563EB", False, "Đã lưu"),
    "APPLIED": ("#EEF2FF", "#4338CA", "#C7D2FE", "#4F46E5", False, "Đã ứng tuyển"),
    "INTERVIEW": ("#FFFBEB", "#B45309", "#FDE68A", "#F59E0B", False, "Phỏng vấn"),
    "ACCEPTED": ("#ECFDF5", "#047857", "#A7F3D0", "#10B981", False, "Được chấp nhận"),
    "REJECTED": ("#FFF1F2", "#BE123C", "#FECDD3", "#F43F5E", False, "Bị từ chối"),
    "ONLINE": ("#ECFDF5", "#047857", "#A7F3D0", "#10B981", False, "Đang kết nối"),
    "RUNNING": ("#EFF6FF", "#1D4ED8", "#BFDBFE", "#2563EB", False, "Đang chạy"),
    "READY": ("#ECFDF5", "#047857", "#A7F3D0", "#10B981", False, "Sẵn sàng"),
    "SUCCEEDED": ("#ECFDF5", "#047857", "#A7F3D0", "#10B981", False, "Thành công"),
    "SUCCESS": ("#ECFDF5", "#047857", "#A7F3D0", "#10B981", False, "Thành công"),
    "CONFIGURED": ("#EEF2FF", "#4338CA", "#C7D2FE", "#4F46E5", False, "Đã cấu hình"),
    "PENDING": ("#FFFBEB", "#B45309", "#FDE68A", "#F59E0B", False, "Đang chờ"),
    "SKIPPED": ("#F1F5F9", "#475569", "#CBD5E1", "#64748B", False, "Bỏ qua"),
    "FAILED": ("#FFF1F2", "#BE123C", "#FECDD3", "#F43F5E", False, "Thất bại"),
    "ERROR": ("#FFF1F2", "#BE123C", "#FECDD3", "#F43F5E", False, "Lỗi"),
    "LOCKED": ("#FFF1F2", "#BE123C", "#FECDD3", "#F43F5E", False, "Đã khóa"),
    "ENABLED": ("#ECFDF5", "#047857", "#A7F3D0", "#10B981", False, "Hoạt động"),
    "DISABLED": ("#F1F5F9", "#475569", "#CBD5E1", "#64748B", False, "Tắt"),
    "UNKNOWN": ("#F1F5F9", "#475569", "#CBD5E1", "#64748B", False, "Chưa xác định"),
}


# ============================================================================
# GLOBAL STYLESHEET (CLEAN MINIMAL LIGHT BI)
# ============================================================================

GLOBAL_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap');
:root {
  --ui-bg: #EEF2F7;
  --ui-card: #FFFFFF;
  --ui-border: #DCE3EE;
  --ui-border-strong: #CBD5E1;
  --ui-primary: #2563EB;
  --ui-primary-hover: #1D4ED8;
  --ui-primary-soft: #EFF6FF;
  --ui-text: #0F172A;
  --ui-text-sec: #475569;
  --ui-muted: #64748B;
  --ui-sans: 'Be Vietnam Pro', 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  --ui-radius: 14px;
  --ui-radius-sm: 9px;
  --ui-shadow: 0 2px 6px rgba(15, 23, 42, 0.05), 0 8px 20px rgba(15, 23, 42, 0.04);
  --ui-shadow-hover: 0 8px 24px rgba(37, 99, 235, 0.10), 0 2px 6px rgba(15, 23, 42, 0.04);
}
html, body, .stApp, [class*="css"], .stMarkdown, .stSelectbox, .stMultiSelect,
.stTextInput, .stNumberInput, .stTextArea, .stRadio, .stCheckbox,
[data-testid="stAppViewContainer"], [data-testid="stSidebar"],
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] p, [data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p, [data-testid="stSidebarNavItems"] header,
[data-testid="stSidebarNavSeparator"], [data-testid="stSidebarNavLink"] span,
[data-testid="stTab"] p, button, button p, input, textarea, select {
  font-family: var(--ui-sans) !important;
  -webkit-font-smoothing: antialiased !important;
  -moz-osx-font-smoothing: grayscale !important;
  text-rendering: optimizeLegibility !important;
}
html body .stApp span[data-testid="stIconMaterial"],
html body span[data-testid="stIconMaterial"],
[data-testid="stIconMaterial"],
[class*="material-symbols"] {
  font-family: 'Material Symbols Rounded' !important;
  font-feature-settings: 'liga' 1 !important;
}
html, body, .stApp, [data-testid="stAppViewContainer"] {
  background: var(--ui-bg) !important;
  background-image: none !important;
  color: var(--ui-text) !important;
}
#MainMenu, footer, [data-testid="stFooter"], [data-testid="stMainMenu"],
[data-testid="stToolbarActions"], [data-testid="stAppDeployButton"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] {
  display: none !important;
}
[data-testid="stToolbar"] { background: transparent !important; pointer-events: none; }
[data-testid="stHeader"] {
  height: 0 !important; min-height: 0 !important; background: transparent !important;
  pointer-events: none; overflow: visible;
}
[data-testid="stHeader"] button, [data-testid="stExpandSidebarButton"] {
  pointer-events: auto !important;
}
[data-testid="stExpandSidebarButton"] {
  background: #FFFFFF !important;
  border: 1px solid var(--ui-border-strong) !important;
  color: var(--ui-text) !important;
  border-radius: 8px !important;
  box-shadow: var(--ui-shadow) !important;
  margin-top: 0.65rem;
  margin-left: 0.65rem;
}
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style) {
  display: none !important;
  margin: 0 !important;
  padding: 0 !important;
}
.block-container {
  max-width: 1460px !important;
  padding: 1.25rem 2rem 2.5rem !important;
}
h1, h2, h3, h4 {
  font-family: var(--ui-sans) !important;
  color: var(--ui-text) !important;
  letter-spacing: -0.01em !important;
  line-height: 1.35 !important;
}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {
  color: #334155;
  font-size: 14px;
  line-height: 1.55;
}
[data-testid="stMarkdownContainer"] strong { color: var(--ui-text); }
[data-testid="stMarkdownContainer"] code {
  background: #F1F5F9 !important;
  color: #1E293B !important;
  border: 1px solid #E2E8F0 !important;
  border-radius: 4px !important;
  padding: 1px 5px !important;
  font-size: 12.5px !important;
}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
  color: var(--ui-muted) !important;
  font-size: 13px !important;
  line-height: 1.5 !important;
  opacity: 1 !important;
}
/* Soft Sky-Blue Glass Sidebar */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #E0F2FE 0%, #EFF6FF 34%, #F8FAFF 75%, #FFFFFF 100%) !important;
  border-right: 1px solid #BFDBFE !important;
  box-shadow: 4px 0 22px rgba(37, 99, 235, 0.07) !important;
}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
  background: transparent !important;
}
@media (min-width: 769px) {
  [data-testid="stSidebar"][aria-expanded="true"] {
    min-width: 292px !important;
    max-width: 292px !important;
  }
}
[data-testid="stSidebarNavItems"] header, [data-testid="stSidebarNavSeparator"] {
  font-size: 11.5px !important;
  font-weight: 700 !important;
  letter-spacing: 0.05em !important;
  text-transform: uppercase !important;
  color: #1E40AF !important;
}
[data-testid="stSidebarNavLink"] {
  border-radius: 10px !important;
  padding: 0.5rem 0.8rem !important;
  margin: 3px 4px !important;
  color: #334155 !important;
}
[data-testid="stSidebarNavLink"] span {
  font-size: 14px !important;
  font-weight: 500 !important;
  color: inherit !important;
}
[data-testid="stSidebarNavLink"]:hover {
  background: rgba(255, 255, 255, 0.75) !important;
  color: #0F172A !important;
}
[data-testid="stSidebarNavLink"][aria-current="page"] {
  background: #FFFFFF !important;
  border: 1px solid #BFDBFE !important;
  color: #1D4ED8 !important;
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.10), inset 3px 0 0 #2563EB !important;
}
[data-testid="stSidebarNavLink"][aria-current="page"] span {
  font-weight: 700 !important;
  color: #1D4ED8 !important;
}
.bi-sidebar-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  color: #FFFFFF;
  background: linear-gradient(135deg, #2563EB 0%, #3B82F6 60%, #0EA5E9 100%);
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 12px;
  padding: 10px 14px;
  margin: 2px 0 14px;
  box-shadow: 0 6px 16px rgba(37, 99, 235, 0.24);
}
.bi-sidebar-title-left {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.bi-sidebar-count {
  font-size: 11.5px;
  font-weight: 700;
  color: #1D4ED8;
  background: #FFFFFF;
  border-radius: 999px;
  padding: 2px 9px;
  white-space: nowrap;
}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {
  font-size: 13px !important;
  font-weight: 700 !important;
  color: #1E3A8A !important;
}
[data-testid="stSidebar"] [data-testid="stTextInputRootElement"],
[data-testid="stSidebar"] [data-baseweb="select"] > div {
  background-color: #FFFFFF !important;
  border: 1px solid #BFDBFE !important;
  border-radius: 10px !important;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.06) !important;
}
[data-testid="stSidebar"] [data-testid="stCheckbox"] {
  background: rgba(255, 255, 255, 0.92) !important;
  border: 1px solid #BFDBFE !important;
  border-radius: 10px !important;
  padding: 9px 12px !important;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.05) !important;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%) !important;
  border: none !important;
  border-radius: 10px !important;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.24) !important;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] {
  background: rgba(255, 255, 255, 0.92) !important;
  border: 1px solid #93C5FD !important;
  color: #1D4ED8 !important;
  border-radius: 10px !important;
  font-weight: 600 !important;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover {
  background: #EFF6FF !important;
  border-color: #2563EB !important;
}
/* Inputs & Labels */
[data-testid="stWidgetLabel"] p {
  font-size: 13px !important;
  font-weight: 600 !important;
  line-height: 1.4 !important;
  color: #334155 !important;
}
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"],
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {
  background-color: #FFFFFF !important;
  border: 1px solid var(--ui-border-strong) !important;
  border-radius: 8px !important;
  color: var(--ui-text) !important;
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
  border-color: var(--ui-primary) !important;
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.14) !important;
}
input, textarea {
  color: var(--ui-text) !important;
  font-size: 13.5px !important;
}
input::placeholder, textarea::placeholder {
  color: #94A3B8 !important;
  opacity: 1 !important;
}
[data-baseweb="tag"] {
  background: #EFF6FF !important;
  border: 1px solid #BFDBFE !important;
  border-radius: 6px !important;
  color: #1D4ED8 !important;
  font-size: 12px !important;
  font-weight: 500 !important;
}
[data-baseweb="tag"] span { color: #1D4ED8 !important; }
/* Tabs */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  gap: 6px !important;
  border-bottom: 1px solid var(--ui-border) !important;
}
[data-testid="stTabs"] button[role="tab"] {
  font-size: 13.5px !important;
  font-weight: 600 !important;
  color: var(--ui-muted) !important;
  padding: 6px 12px !important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  color: var(--ui-primary) !important;
}
/* White Cards (12px radius, thin border, very subtle shadow) */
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
  background: var(--ui-card) !important;
  border: 1px solid var(--ui-border) !important;
  border-radius: var(--ui-radius) !important;
  padding: 1.25rem 1.35rem !important;
  box-shadow: var(--ui-shadow) !important;
  box-sizing: border-box !important;
  width: 100% !important;
  min-width: 0 !important;
  transition: border-color 0.18s ease, box-shadow 0.18s ease !important;
}
[class*="st-key-bento_"]:hover,
.st-key-job_table:hover,
.st-key-selected_job_detail_card:hover {
  border-color: #BFDBFE !important;
  box-shadow: var(--ui-shadow-hover) !important;
}
[class*="st-key-bento_"] > [data-testid="stVerticalBlockBorderWrapper"],
[class*="st-key-hud_panel_"] > [data-testid="stVerticalBlockBorderWrapper"],
[class*="st-key-saved_card_"] > [data-testid="stVerticalBlockBorderWrapper"],
[class*="st-key-application_card_"] > [data-testid="stVerticalBlockBorderWrapper"],
[class*="st-key-quality_card_"] > [data-testid="stVerticalBlockBorderWrapper"],
[class*="_filter_card"] > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-selected_job_detail_card > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-identity_node_card > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-profile_editor_card > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-user_provision_card > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-user_list_card > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-job_table > [data-testid="stVerticalBlockBorderWrapper"] {
  border: none !important;
  box-shadow: none !important;
  padding: 0 !important;
  background: transparent !important;
}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stForm"],
[class*="st-key-"] [data-testid="stForm"] {
  background: #F8FAFC !important;
  border: 1px solid var(--ui-border) !important;
  box-shadow: none !important;
  padding: 0.95rem !important;
}
[data-testid="stColumn"] { min-width: 0 !important; }
[data-testid="stExpander"] {
  background: var(--ui-card) !important;
  border: 1px solid var(--ui-border) !important;
  border-radius: var(--ui-radius-sm) !important;
  box-shadow: none !important;
}
[data-testid="stDataFrame"], [data-testid="stDataEditor"] {
  width: 100% !important;
  max-width: 100% !important;
  box-sizing: border-box !important;
  background: #FFFFFF !important;
  border: 1px solid var(--ui-border) !important;
  border-radius: var(--ui-radius-sm) !important;
}
/* Dialogs */
div[data-testid="stDialog"] div[role="dialog"] {
  background: #FFFFFF !important;
  border: 1px solid var(--ui-border) !important;
  border-radius: 12px !important;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.12) !important;
}
div[data-testid="stDialog"] div[data-testid="stForm"] {
  border: 0 !important;
  padding: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
}
.auth-dialog-banner {
  padding: 14px 16px;
  border-radius: 10px;
  background: #EFF6FF;
  border: 1px solid #DBEAFE;
  color: #0F172A;
  margin-bottom: 14px;
}
.auth-dialog-banner strong {
  display: block;
  font-size: 15px;
  font-weight: 700;
  margin-bottom: 3px;
  color: #1E3A8A;
}
.auth-dialog-banner span {
  font-size: 13px;
  color: #475569;
}
/* Buttons */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--ui-primary) !important;
  border: 1px solid var(--ui-primary) !important;
  color: #FFFFFF !important;
  border-radius: 8px !important;
  font-size: 13.5px !important;
  font-weight: 600 !important;
  box-shadow: none !important;
}
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primaryFormSubmit"] p {
  color: #FFFFFF !important;
  font-size: 13.5px !important;
  font-weight: 600 !important;
}
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: var(--ui-primary-hover) !important;
  border-color: var(--ui-primary-hover) !important;
}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stLinkButton"] a, [data-testid="stDownloadButton"] button {
  background: #FFFFFF !important;
  border: 1px solid var(--ui-border-strong) !important;
  color: #334155 !important;
  border-radius: 8px !important;
  font-size: 13.5px !important;
  font-weight: 500 !important;
}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stLinkButton"] a:hover, [data-testid="stDownloadButton"] button:hover {
  background: #F8FAFC !important;
  border-color: var(--ui-primary) !important;
  color: var(--ui-primary) !important;
}
[class*="st-key-danger_"] button,
.st-key-delete_job_start button,
.st-key-confirm_delete_job [data-testid*="FormSubmit"],
.st-key-btn_cleanup_expired_jobs button,
.st-key-confirm_hide_expired_btn button,
.st-key-btn_stop_crawl button {
  background: #E11D48 !important;
  border: 1px solid #BE123C !important;
  color: #FFFFFF !important;
}
[class*="st-key-danger_"] button p,
.st-key-delete_job_start button p,
.st-key-confirm_delete_job [data-testid*="FormSubmit"] p,
.st-key-btn_cleanup_expired_jobs button p,
.st-key-confirm_hide_expired_btn button p,
.st-key-btn_stop_crawl button p {
  color: #FFFFFF !important;
}
/* 1. Artistic Living Aurora Mesh + Silk-Wave Hero Header */
@keyframes bi-live-pulse {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.25); opacity: 0.65; }
}
@keyframes bi-aurora-drift {
  0%, 100% { transform: translate(0px, 0px) scale(1); }
  50% { transform: translate(18px, -10px) scale(1.08); }
}
@keyframes bi-aurora-drift-rev {
  0%, 100% { transform: translate(0px, 0px) scale(1); }
  50% { transform: translate(-16px, 12px) scale(1.06); }
}
@media (prefers-reduced-motion: reduce) {
  .bi-hero-orb { animation: none !important; }
}
.bi-hero {
  position: relative;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 28px;
  background:
    radial-gradient(620px circle at 15% 15%, rgba(224, 242, 254, 0.92), transparent 60%),
    radial-gradient(540px circle at 58% 90%, rgba(165, 180, 252, 0.55), transparent 62%),
    radial-gradient(500px circle at 92% 18%, rgba(56, 189, 248, 0.52), transparent 58%),
    linear-gradient(120deg, #E0F2FE 0%, #BAE6FD 34%, #BFDBFE 68%, #93C5FD 100%);
  border: 1px solid rgba(59, 130, 246, 0.34);
  border-radius: 18px;
  padding: 24px 28px;
  margin-bottom: 22px;
  box-shadow: 0 12px 32px rgba(37, 99, 235, 0.14), 0 2px 6px rgba(15, 23, 42, 0.04);
  overflow: hidden;
}
.bi-hero::before {
  content: "";
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 4px;
  background: linear-gradient(90deg, #0EA5E9 0%, #2563EB 45%, #6366F1 80%, #2DD4BF 100%);
  z-index: 2;
}
.bi-hero-orb {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
  filter: blur(44px);
  z-index: 0;
}
.bi-hero-orb-1 {
  width: 260px; height: 260px;
  top: -85px; left: 26%;
  background: rgba(56, 189, 248, 0.45);
  animation: bi-aurora-drift 13s ease-in-out infinite;
}
.bi-hero-orb-2 {
  width: 290px; height: 290px;
  bottom: -120px; left: 48%;
  background: rgba(99, 102, 241, 0.34);
  animation: bi-aurora-drift-rev 16s ease-in-out infinite;
}
.bi-hero-orb-3 {
  width: 240px; height: 240px;
  top: -70px; right: 8%;
  background: rgba(45, 212, 191, 0.34);
  animation: bi-aurora-drift 15s ease-in-out infinite;
}
.bi-hero-wave {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  pointer-events: none;
  opacity: 0.72;
  z-index: 0;
}
.bi-hero-left {
  display: flex;
  align-items: flex-start;
  gap: 18px;
  min-width: 0;
  z-index: 1;
}
.bi-emblem {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: linear-gradient(135deg, #2563EB 0%, #4F46E5 100%);
  box-shadow: 0 8px 18px rgba(37, 99, 235, 0.28);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.bi-hero-kicker {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  font-weight: 700;
  color: #047857;
  background: #ECFDF5;
  border: 1px solid #A7F3D0;
  border-radius: 999px;
  padding: 3px 11px;
  margin-bottom: 8px;
}
.bi-live-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #10B981;
  animation: bi-live-pulse 2s ease-in-out infinite;
}
.bi-hero-title {
  font-size: clamp(1.45rem, 2.1vw, 1.92rem) !important;
  font-weight: 800 !important;
  letter-spacing: -0.025em !important;
  line-height: 1.24 !important;
  color: #0F172A !important;
  margin: 0 !important;
  padding: 0 !important;
}
.bi-hero-accent {
  background: linear-gradient(90deg, #1D4ED8 0%, #4F46E5 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}
.bi-hero-sub {
  font-size: 14px;
  font-weight: 500;
  color: #1E293B;
  margin-top: 6px;
  line-height: 1.5;
  max-width: 640px;
}
.bi-hero-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 13px;
}
.bi-hero-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: #1E40AF;
  background: rgba(255, 255, 255, 0.88);
  border: 1px solid #DBEAFE;
  border-radius: 999px;
  padding: 4px 12px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.bi-clock-box {
  min-width: 236px;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  padding: 15px 20px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #DBEAFE;
  box-shadow: 0 4px 16px rgba(37, 99, 235, 0.07);
  flex-shrink: 0;
  z-index: 1;
}
.bi-clock-top {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  color: #2563EB;
  margin-bottom: 4px;
}
.bi-clock-digits {
  font-size: 1.65rem;
  font-weight: 800;
  color: #0F172A;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
  line-height: 1.15;
}
.bi-clock-date {
  font-size: 13px;
  font-weight: 500;
  color: #475569;
  margin-top: 4px;
}
.bi-clock-foot {
  width: 100%;
  text-align: right;
  font-size: 11.5px;
  font-weight: 600;
  color: #64748B;
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px solid #EEF2F7;
}
/* 2. High-Contrast Accent KPI Cards */
.bi-kpi {
  position: relative;
  background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFF 100%);
  border: 1px solid var(--ui-border);
  border-top: 4px solid #2563EB;
  border-radius: var(--ui-radius);
  padding: 18px 20px;
  min-height: 132px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  box-shadow: var(--ui-shadow);
  box-sizing: border-box;
  margin-bottom: 8px;
  transition: transform 0.16s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}
.bi-kpi:hover {
  transform: translateY(-2px);
  box-shadow: var(--ui-shadow-hover);
}
.bi-kpi[data-accent="indigo"] {
  border-top-color: #4F46E5;
  background: linear-gradient(180deg, #FFFFFF 0%, #F8F7FF 100%);
}
.bi-kpi[data-accent="emerald"] {
  border-top-color: #059669;
  background: linear-gradient(180deg, #FFFFFF 0%, #F4FBF8 100%);
}
.bi-kpi[data-accent="sky"] {
  border-top-color: #0284C7;
  background: linear-gradient(180deg, #FFFFFF 0%, #F4FAFF 100%);
}
.bi-kpi[data-accent="amber"] { border-top-color: #D97706; }
.bi-kpi[data-accent="rose"] { border-top-color: #E11D48; }
.bi-kpi-has-meta {
  min-height: 142px;
}
.bi-kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.bi-kpi-label {
  font-size: 13.5px;
  font-weight: 700;
  line-height: 1.35;
  color: #334155;
}
.bi-kpi-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: #EFF6FF;
  border: 1px solid #DBEAFE;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.bi-kpi[data-accent="indigo"] .bi-kpi-icon { background: #EEF2FF; border-color: #E0E7FF; }
.bi-kpi[data-accent="emerald"] .bi-kpi-icon { background: #ECFDF5; border-color: #D1FAE5; }
.bi-kpi[data-accent="sky"] .bi-kpi-icon { background: #E0F2FE; border-color: #BAE6FD; }
.bi-kpi[data-accent="amber"] .bi-kpi-icon { background: #FFFBEB; border-color: #FEF3C7; }
.bi-kpi[data-accent="rose"] .bi-kpi-icon { background: #FFF1F2; border-color: #FFE4E6; }
.bi-kpi-bottom {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: auto;
  padding-top: 8px;
}
.bi-kpi-value {
  font-size: clamp(1.8rem, 2.2vw, 2.2rem);
  font-weight: 800;
  color: #0F172A;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.025em;
  line-height: 1.1;
}
.bi-delta {
  display: inline-flex;
  align-items: center;
  font-size: 12.5px;
  font-weight: 700;
  line-height: 1.3;
  padding: 3px 10px;
  border-radius: 999px;
  white-space: nowrap;
}
.bi-delta[data-tone="positive"] { background: #D1FAE5; color: #065F46; }
.bi-delta[data-tone="negative"] { background: #FFE4E6; color: #9F1239; }
.bi-delta[data-tone="warning"] { background: #FEF3C7; color: #92400E; }
.bi-delta[data-tone="neutral"] { background: #DBEAFE; color: #1E40AF; }
.bi-kpi-caption {
  font-size: 12.5px;
  line-height: 1.4;
  color: #64748B;
  margin-top: 4px;
}
/* 3. Prominent Section & Card Headers */
.bi-section {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 6px 0 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid #EEF2F7;
}
.bi-section-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.bi-section-bar {
  width: 4px;
  height: 20px;
  border-radius: 999px;
  background: linear-gradient(180deg, #2563EB 0%, #4F46E5 100%);
  flex-shrink: 0;
}
.bi-section-icon {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: #EFF6FF;
  border: 1px solid #DBEAFE;
  display: inline-grid;
  place-items: center;
  flex-shrink: 0;
}
.bi-section-title {
  font-size: 1.06rem !important;
  font-weight: 700 !important;
  line-height: 1.35 !important;
  color: #0F172A !important;
  margin: 0 !important;
  padding: 0 !important;
}
.bi-section-sub {
  font-size: 13px !important;
  color: #64748B !important;
  margin: 3px 0 0 !important;
  line-height: 1.45 !important;
}
.bi-section-badge {
  font-size: 12px;
  font-weight: 600;
  color: #1D4ED8;
  background: #EFF6FF;
  border: 1px solid #DBEAFE;
  border-radius: 999px;
  padding: 2px 10px;
  white-space: nowrap;
}
/* 4. Status Badges & Job Cards */
.bi-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  border-radius: 999px;
  white-space: nowrap;
}
.bi-badge-sm { font-size: 11.5px; padding: 2px 9px; }
.bi-badge-md { font-size: 12px; padding: 3px 11px; }
.bi-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.bi-job {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  padding-bottom: 12px;
  margin-bottom: 12px;
  border-bottom: 1px solid var(--ui-border);
}
.bi-job-main { min-width: 0; flex: 1; }
.bi-job-title {
  font-size: 1.02rem;
  font-weight: 700;
  color: #0F172A;
  margin: 0 0 6px;
  line-height: 1.4;
}
.bi-job-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-size: 13px;
  color: #475569;
}
.bi-job-meta-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.bi-job-company {
  color: #0F172A;
  font-weight: 600;
}
.bi-job-pills {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 9px;
}
.bi-salary-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  font-weight: 600;
  color: #047857;
  background: #ECFDF5;
  border: 1px solid #A7F3D0;
  border-radius: 6px;
  padding: 2px 9px;
}
.bi-skill-tag {
  font-size: 12px;
  font-weight: 500;
  color: #1E40AF;
  background: #EFF6FF;
  border: 1px solid #DBEAFE;
  border-radius: 6px;
  padding: 2px 8px;
}
.bi-job-aside {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 5px;
  flex-shrink: 0;
}
.bi-job-time {
  font-size: 12px;
  color: #64748B;
}
.bi-job-notice {
  font-size: 12.5px;
  line-height: 1.45;
  color: #B45309;
  background: #FFFBEB;
  border: 1px solid #FDE68A;
  border-radius: 8px;
  padding: 7px 11px;
  margin-top: 9px;
}
/* 5. Quality & Health Cards */
.bi-quality {
  background: var(--ui-card);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  padding: 16px 18px;
  margin-bottom: 10px;
  box-shadow: var(--ui-shadow);
}
.bi-quality-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 8px;
}
.bi-quality-title { font-size: 13.5px; font-weight: 600; color: #0F172A; }
.bi-quality-score { font-size: 13px; font-weight: 700; color: #2563EB; }
.bi-quality-track {
  width: 100%; height: 7px; background: #E5E7EB; border-radius: 999px; overflow: hidden;
}
.bi-quality-fill {
  height: 100%; background: #2563EB; border-radius: 999px;
}
.bi-quality-fill[data-tone="warning"] { background: #D97706; }
.bi-quality-sub { font-size: 12.5px; color: #64748B; margin-top: 6px; }
.bi-node-card {
  background: #F8FAFC;
  border: 1px solid var(--ui-border);
  border-radius: 10px;
  padding: 14px 16px;
  height: 100%;
}
.bi-node-top {
  display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 4px;
}
.bi-node-name { font-size: 13px; font-weight: 700; color: #0F172A; }
.bi-node-desc { font-size: 12.5px; color: #64748B; }
[data-testid="stSidebar"] [data-testid="stForm"] {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  padding: 0 !important;
}
[data-testid="stSidebar"] .st-key-auth_panel {
  margin-top: 16px;
  padding: 14px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #DBEAFE;
  border-radius: 12px;
  box-shadow: 0 2px 10px rgba(37, 99, 235, 0.06);
}
@media (max-width: 768px) {
  .block-container { padding: 1rem 1rem 2rem !important; }
  .bi-hero { flex-direction: column; align-items: flex-start; padding: 14px 16px; }
  .bi-clock-box { width: 100%; align-items: flex-start; }
  .bi-job { flex-direction: column; }
  .bi-job-aside { align-items: flex-start; }
}
"""


def apply_global_styles() -> None:
    """Inject Vietnamese fonts and clean light BI stylesheet safely without raw CSS leakage."""
    compact_css = "\n".join(line for line in GLOBAL_CSS.splitlines() if line.strip())
    st.markdown(f"<style>\n{compact_css}\n</style>", unsafe_allow_html=True)


# ============================================================================
# UI COMPONENTS
# ============================================================================

def _keep_compound_units(text: str) -> str:
    result = str(text)
    for phrase in ("kỹ năng", "đơn vị", "việc làm", "phát sinh"):
        result = result.replace(phrase, phrase.replace(" ", "\u00a0"))
    return result


def _hero_wave_bg_img() -> str:
    """Return a translucent flowing silk-wave SVG <img> for artistic Hero depth."""
    wave_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 220" preserveAspectRatio="none">'
        '<defs>'
        '<linearGradient id="w1" x1="0%" y1="0%" x2="100%" y2="0%">'
        '<stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.10"/>'
        '<stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.42"/>'
        '<stop offset="100%" stop-color="#38BDF8" stop-opacity="0.22"/>'
        '</linearGradient>'
        '<linearGradient id="w2" x1="0%" y1="100%" x2="100%" y2="0%">'
        '<stop offset="0%" stop-color="#6366F1" stop-opacity="0.16"/>'
        '<stop offset="55%" stop-color="#FFFFFF" stop-opacity="0.34"/>'
        '<stop offset="100%" stop-color="#2DD4BF" stop-opacity="0.20"/>'
        '</linearGradient>'
        '</defs>'
        '<path d="M0,155 C220,75 430,215 690,120 C910,40 1060,115 1200,65 L1200,220 L0,220 Z" fill="url(#w1)"/>'
        '<path d="M0,190 C260,140 500,60 780,145 C980,205 1100,145 1200,118 L1200,220 L0,220 Z" fill="url(#w2)"/>'
        '<path d="M0,152 C220,72 430,212 690,117 C910,37 1060,112 1200,62" fill="none" stroke="rgba(255,255,255,0.55)" stroke-width="1.6"/>'
        '<circle cx="690" cy="117" r="3.5" fill="rgba(255,255,255,0.85)"/>'
        '<circle cx="910" cy="72" r="2.8" fill="rgba(255,255,255,0.75)"/>'
        '</svg>'
    )
    b64 = base64.b64encode(wave_svg.encode("utf-8")).decode("ascii")
    return f'<img class="bi-hero-wave" src="data:image/svg+xml;base64,{b64}" alt="" />'


def render_hero_banner(
    title: str = "Thị trường việc làm CNTT Việt Nam",
    subtitle: str = "",
    eyebrow: str = "",
    tags: Sequence[str] | None = None,
    icon: str = "briefcase",
    show_vn_clock: bool = False,
    right_badge: str = "",
) -> None:
    """Render an artistic living Aurora Mesh & Silk-Wave Hero Header with live Vietnam clock."""
    svg = lucide_svg(icon, size=24, color="#FFFFFF")
    clock_svg = lucide_svg("clock", size=13, color="#2563EB")
    aurora_layers = (
        '<span class="bi-hero-orb bi-hero-orb-1"></span>'
        '<span class="bi-hero-orb bi-hero-orb-2"></span>'
        '<span class="bi-hero-orb bi-hero-orb-3"></span>'
        f"{_hero_wave_bg_img()}"
    )

    # Highlight 'CNTT Việt Nam' smoothly when present in title
    escaped_title = escape(title)
    if "CNTT Việt Nam" in title:
        escaped_title = escaped_title.replace(
            "CNTT Việt Nam",
            '<span class="bi-hero-accent">CNTT Việt Nam</span>',
            1,
        )

    kicker_html = (
        f'<div class="bi-hero-kicker"><span class="bi-live-dot"></span>{escape(eyebrow)}</div>'
        if eyebrow
        else ""
    )
    sub_html = f'<div class="bi-hero-sub">{escape(subtitle)}</div>' if subtitle else ""

    pill_icons = ("activity", "dollar", "cpu", "globe")
    pills_html = ""
    if tags:
        chips = "".join(
            f'<span class="bi-hero-pill">{lucide_svg(pill_icons[i % len(pill_icons)], 13, color="#2563EB")}{escape(str(t))}</span>'
            for i, t in enumerate(tags)
            if str(t).strip()
        )
        if chips:
            pills_html = f'<div class="bi-hero-pills">{chips}</div>'

    if show_vn_clock:
        st.html(
            textwrap.dedent(
                f"""\
                <header class="bi-hero">
                  {aurora_layers}
                  <div class="bi-hero-left">
                    <div class="bi-emblem">{svg}</div>
                    <div>
                      {kicker_html}
                      <h1 class="bi-hero-title">{escaped_title}</h1>
                      {sub_html}
                      {pills_html}
                    </div>
                  </div>
                  <div class="bi-clock-box" id="bi-vn-clock">
                    <div class="bi-clock-top">{clock_svg}<span>Giờ Việt Nam</span></div>
                    <time class="bi-clock-digits" aria-label="Giờ Việt Nam">--:--:--</time>
                    <div class="bi-clock-date">--/--/----</div>
                    <div class="bi-clock-foot">Phạm vi: Toàn quốc · VN</div>
                  </div>
                </header>
                <script>
                (() => {{
                    const root = document.getElementById('bi-vn-clock');
                    if (!root) return;
                    clearInterval(window.__vnBiClockTimer);
                    const zone = 'Asia/Ho_Chi_Minh';
                    const clock = new Intl.DateTimeFormat('en-GB', {{
                        timeZone: zone, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
                    }});
                    const calendar = new Intl.DateTimeFormat('vi-VN', {{
                        timeZone: zone, weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric'
                    }});
                    function tick() {{
                        if (!root.isConnected) {{ clearInterval(window.__vnBiClockTimer); return; }}
                        const now = new Date();
                        root.querySelector('time').textContent = clock.format(now);
                        root.querySelector('.bi-clock-date').textContent = calendar.format(now);
                    }}
                    tick();
                    window.__vnBiClockTimer = setInterval(tick, 1000);
                }})();
                </script>"""
            ),
            unsafe_allow_javascript=True,
        )
        return

    aside_html = (
        f'<div class="bi-clock-box"><span class="bi-section-badge">{escape(right_badge)}</span></div>'
        if right_badge
        else ""
    )
    st.markdown(
        f'<div class="bi-hero">{aurora_layers}<div class="bi-hero-left"><div class="bi-emblem">{svg}</div>'
        f'<div>{kicker_html}<div class="bi-hero-title">{escaped_title}</div>{sub_html}{pills_html}</div></div>'
        f"{aside_html}</div>",
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str | int | float,
    delta: str | None = None,
    delta_tone: str = "neutral",
    icon: str = "briefcase",
    caption: str = "",
    accent: str = "blue",
) -> None:
    """Render a clean, uniform-height white KPI card."""
    tone = delta_tone if delta_tone in ("positive", "negative", "warning", "neutral") else "neutral"
    accent_map = {
        "blue": "blue",
        "cyan": "sky",
        "sky": "sky",
        "indigo": "indigo",
        "slate": "indigo",
        "emerald": "emerald",
        "amber": "amber",
        "rose": "rose",
    }
    accent_key = accent_map.get(accent, "blue")
    icon_colors = {
        "blue": "#2563EB",
        "sky": "#0284C7",
        "indigo": "#4F46E5",
        "emerald": "#059669",
        "amber": "#D97706",
        "rose": "#E11D48",
    }
    icon_html = (
        f'<span class="bi-kpi-icon">{lucide_svg(icon, 16, color=icon_colors[accent_key])}</span>'
        if icon
        else ""
    )
    delta_html = (
        f' <span class="bi-delta" data-tone="{tone}">{escape(_keep_compound_units(str(delta)))}</span>'
        if delta
        else ""
    )
    caption_html = (
        f'<div class="bi-kpi-caption">{escape(_keep_compound_units(str(caption)))}</div>'
        if caption
        else ""
    )
    extra_cls = " bi-kpi-has-meta" if caption else ""

    st.markdown(
        f'<div class="bi-kpi{extra_cls}" data-accent="{accent_key}">'
        f'<div class="bi-kpi-top"><span class="bi-kpi-label">{escape(str(label))}</span>{icon_html}</div>'
        f'<div><div class="bi-kpi-bottom"><span class="bi-kpi-value">{escape(str(value))}</span>{delta_html}</div>'
        f"{caption_html}</div></div>",
        unsafe_allow_html=True,
    )


def render_section_header(
    title: str,
    subtitle: str = "",
    badge: str = "",
    icon: str = "",
) -> None:
    """Render a prominent section or card title with tinted icon or vertical accent bar."""
    lead_html = (
        f'<span class="bi-section-icon">{lucide_svg(icon, 16, color="#2563EB")}</span>'
        if icon
        else '<span class="bi-section-bar"></span>'
    )
    sub_html = f'<p class="bi-section-sub">{escape(subtitle)}</p>' if subtitle else ""
    badge_html = f'<span class="bi-section-badge">{escape(badge)}</span>' if badge else ""
    st.markdown(
        f'<div class="bi-section"><div>'
        f'<div class="bi-section-title-row">{lead_html}<h3 class="bi-section-title">{escape(title)}</h3></div>'
        f"{sub_html}</div>{badge_html}</div>",
        unsafe_allow_html=True,
    )


def status_badge_html(status: str, label_text: str | None = None, size: str = "md") -> str:
    code = str(status or "UNKNOWN").strip().upper()
    bg, fg, border, dot, _pulse, default_label = STATUS_THEMES.get(code, STATUS_THEMES["UNKNOWN"])
    display = label_text if label_text is not None else default_label
    size_cls = "bi-badge-sm" if size == "sm" else "bi-badge-md"
    return (
        f'<span class="bi-badge {size_cls}" '
        f'style="background:{bg};color:{fg};border:1px solid {border};">'
        f'<span class="bi-dot" style="background:{dot};"></span>'
        f"{escape(str(display))}</span>"
    )


def render_status_badge(
    status: str,
    label_text: str | None = None,
    size: str = "md",
    as_html: bool = False,
) -> str | None:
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
    meta_items = []
    if company:
        meta_items.append(
            f'<span class="bi-job-meta-item bi-job-company">{lucide_svg("building", 13, color="#2563EB")} {escape(company)}</span>'
        )
    if location:
        meta_items.append(
            f'<span class="bi-job-meta-item">{lucide_svg("map_pin", 13, color="#64748B")} {escape(location)}</span>'
        )
    if level:
        meta_items.append(
            f'<span class="bi-job-meta-item">{lucide_svg("layers", 13, color="#4F46E5")} {escape(level)}</span>'
        )
    meta_html = f'<div class="bi-job-meta">{"".join(meta_items)}</div>' if meta_items else ""

    pills = []
    if salary_text and str(salary_text).strip():
        pills.append(
            f'<span class="bi-salary-tag">{lucide_svg("dollar", 12, color="#047857")} {escape(str(salary_text).strip())}</span>'
        )
    if skills:
        for skill in list(skills)[:8]:
            text = str(skill).strip()
            if text:
                pills.append(f'<span class="bi-skill-tag">{escape(text)}</span>')
    pills_html = f'<div class="bi-job-pills">{"".join(pills)}</div>' if pills else ""
    notice_html = f'<div class="bi-job-notice">{escape(notice_text)}</div>' if notice_text else ""

    aside_parts = []
    if status:
        aside_parts.append(status_badge_html(status, label_text=status_label))
    if timestamp_text:
        aside_parts.append(f'<span class="bi-job-time">{escape(timestamp_text)}</span>')
    aside_html = f'<div class="bi-job-aside">{"".join(aside_parts)}</div>' if aside_parts else ""

    st.markdown(
        f'<div class="bi-job"><div class="bi-job-main">'
        f'<div class="bi-job-title">{escape(title or "Chưa xác định vị trí")}</div>'
        f"{meta_html}{pills_html}{notice_html}</div>{aside_html}</div>",
        unsafe_allow_html=True,
    )


def render_quality_bar(
    title: str,
    clean_count: int,
    total_count: int,
    subtitle: str = "",
) -> None:
    total = max(0, int(total_count))
    clean = max(0, min(total, int(clean_count)))
    pct = (clean / total * 100.0) if total > 0 else 100.0
    tone = "primary" if pct >= 80 else "warning"
    sub_html = f'<div class="bi-quality-sub">{escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f'<div class="bi-quality"><div class="bi-quality-head">'
        f'<span class="bi-quality-title">{escape(title)}</span>'
        f'<span class="bi-quality-score">{pct:.1f}% ({clean:,}/{total:,})</span></div>'
        f'<div class="bi-quality-track"><div class="bi-quality-fill" data-tone="{tone}" style="width:{pct:.2f}%;"></div></div>'
        f"{sub_html}</div>",
        unsafe_allow_html=True,
    )


def render_health_card(service_name: str, purpose: str, status: str, status_label: str | None = None) -> None:
    badge = status_badge_html(status, label_text=status_label, size="sm")
    st.markdown(
        f'<div class="bi-node-card"><div class="bi-node-top">'
        f'<span class="bi-node-name">{escape(service_name)}</span>{badge}</div>'
        f'<div class="bi-node-desc">{escape(purpose)}</div></div>',
        unsafe_allow_html=True,
    )


def apply_chart_style(fig, height: int = 330):
    """Apply clean light BI Plotly styling with crisp Vietnamese sans-serif labels."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=20, r=28, t=14, b=32),
        font=dict(
            family="Be Vietnam Pro, Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
            color="#334155",
            size=12.5,
        ),
        colorway=CHART_PALETTE,
        showlegend=False,
        hoverlabel=dict(
            bgcolor="#FFFFFF",
            bordercolor="#CBD5E1",
            font=dict(family="Be Vietnam Pro, Inter, sans-serif", color="#0F172A", size=12.5),
        ),
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor="#F1F5F9",
        zeroline=False,
        showline=True,
        linecolor="#E2E8F0",
        automargin=True,
        tickfont=dict(family="Be Vietnam Pro, Inter, sans-serif", color="#64748B", size=12),
        title_text="",
    )
    fig.update_yaxes(
        showgrid=False,
        zeroline=False,
        showline=False,
        automargin=True,
        tickfont=dict(family="Be Vietnam Pro, Inter, sans-serif", color="#1E293B", size=12.5),
        title_text="",
    )
    return fig


def wrap_chart_labels(values: Iterable[str], width: int = 28) -> list[str]:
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
