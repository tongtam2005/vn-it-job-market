"""Compatibility shim delegating presentation tokens and helpers to utils.ui."""
from utils.ui import (
    CHART_PALETTE as PALETTE,
    TOKENS,
    apply_chart_style,
    apply_global_styles as apply_theme,
    render_hero_banner,
    render_section_header as section_header,
    wrap_chart_labels,
)

BLUE = TOKENS["primary"]


def brand_header():
    render_hero_banner(
        title="Vietnam IT Job Market Analytics",
        subtitle="Khám phá xu hướng tuyển dụng, kỹ năng công nghệ và cơ hội nghề nghiệp CNTT Việt Nam qua dữ liệu.",
        eyebrow="THỊ TRƯỜNG VIỆC LÀM CNTT VIỆT NAM",
        tags=("Xu hướng tuyển dụng", "Kỹ năng công nghệ", "Cơ hội nghề nghiệp"),
        icon="⚡",
        show_vn_clock=True,
    )
