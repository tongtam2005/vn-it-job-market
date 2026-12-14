"""Market Overview — Re-architected as an Asymmetric Bento Telemetry Command Matrix."""
from functools import partial
import hashlib
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analytics.analytics_weekly_kpi_compare import change_label, filter_jobs, weekly_comparison
from core.core_render_request_cache import profiled
from core.core_time_vietnam_convert import latest_observation
from datasource.datasource_jobs_athena_query import load_jobs, load_skills
from moderation.moderation_store_local_json import ModerationError, filter_public_jobs
from ui.ui_job_detail_panel import open_table_job, render_job_details
from ui.ui_labels_vietnamese import message_vi
from utils.ui import (
    CHART_PALETTE as PALETTE,
    apply_chart_style,
    render_kpi_card,
    render_section_header,
    render_status_badge,
    wrap_chart_labels,
)

AWS_REGION = "ap-southeast-1"
os.environ.setdefault("AWS_REGION", AWS_REGION)
os.environ.setdefault("AWS_DEFAULT_REGION", AWS_REGION)


def reset_market_filters():
    for name in ("location", "level", "experience", "company"):
        st.session_state[f"market_filter_{name}"] = []
    st.session_state.market_filter_keyword = ""
    st.session_state.market_filter_salary = False


@profiled("page.dashboard")
def render_page():
    try:
        with st.spinner("SYNCING ATHENA TELEMETRY..."):
            jobs = filter_public_jobs(load_jobs())
            skills = load_skills()
    except ModerationError as error:
        st.error(message_vi(error))
        st.stop()
    except Exception:
        st.error("Lỗi khi kết nối hoặc truy vấn dữ liệu từ AWS Athena.")
        st.caption("Kiểm tra kết nối AWS (`aws login`) hoặc liên hệ quản trị viên.")
        st.stop()

    # ------------------------------------------------------------------------
    # FLOATING SIDEBAR TELEMETRY FILTER DOCK
    # ------------------------------------------------------------------------
    def get_unique_options(column):
        if column not in jobs.columns or jobs[column].empty:
            return []
        return sorted(str(v) for v in jobs[column].dropna().unique().tolist() if str(v).strip())

    st.sidebar.markdown(
        '<div style="font-family:\'Be Vietnam Pro\',sans-serif;font-size:12.5px;font-weight:700;'
        'letter-spacing:0.06em;line-height:1.45;color:#00F0FF;margin:4px 0 10px;">'
        "// THAM SỐ LỌC · BỘ LỌC</div>",
        unsafe_allow_html=True,
    )
    keyword = st.sidebar.text_input("Từ khóa", placeholder="Vị trí hoặc doanh nghiệp...", key="market_filter_keyword")
    selected_location = st.sidebar.multiselect(
        "Địa điểm", get_unique_options("location"), key="market_filter_location", placeholder="Tất cả địa điểm"
    )
    selected_level = st.sidebar.multiselect(
        "Cấp bậc", get_unique_options("level"), key="market_filter_level", placeholder="Tất cả cấp bậc"
    )
    selected_experience = st.sidebar.multiselect(
        "Kinh nghiệm", get_unique_options("experience"), key="market_filter_experience", placeholder="Tất cả kinh nghiệm"
    )
    selected_company = st.sidebar.multiselect(
        "Doanh nghiệp", get_unique_options("company"), key="market_filter_company", placeholder="Tất cả doanh nghiệp"
    )
    salary_only = st.sidebar.toggle("Chỉ tin công khai lương", key="market_filter_salary")

    active_filter_count = sum([
        bool(keyword.strip()),
        bool(selected_location),
        bool(selected_level),
        bool(selected_experience),
        bool(selected_company),
        bool(salary_only),
    ])
    if active_filter_count:
        st.sidebar.caption(f"ACTIVE FILTERS // {active_filter_count} AXIS APPLIED")
    st.sidebar.button("ĐẶT LẠI BỘ LỌC", key="reset_market_filters", on_click=reset_market_filters, width="stretch")

    if jobs.empty:
        st.warning("Không có dữ liệu trong cơ sở dữ liệu.")
        st.stop()

    selections = dict(
        keyword=keyword,
        location=selected_location,
        level=selected_level,
        experience=selected_experience,
        company=selected_company,
        salary_only=salary_only,
    )
    filtered = filter_jobs(jobs, **selections)

    if filtered.empty:
        with st.container(border=True, key="hud_panel_empty_market"):
            st.info("Không có bản ghi nào khớp với tham số truy vấn hiện tại.")
            st.button("ĐẶT LẠI THAM SỐ LỌC", key="reset_empty_filters", on_click=reset_market_filters, type="primary")
        render_job_details(jobs, skills)
        st.stop()

    filtered_ids = set(filtered["job_id"].dropna().tolist())
    filtered_skills = (
        skills[skills["job_id"].isin(filtered_ids)]
        if not skills.empty
        else pd.DataFrame(columns=["job_id", "skill"])
    )

    total_jobs = len(filtered)
    companies_count = filtered["company"].nunique() if "company" in filtered.columns else 0
    salary_jobs_count = int(filtered["salary_available"].sum()) if "salary_available" in filtered.columns else 0
    unique_skills_count = filtered_skills["skill"].nunique() if not filtered_skills.empty else 0
    salary_share = (salary_jobs_count / total_jobs) if total_jobs else 0.0

    last_update = latest_observation(jobs)
    update_text = "N/A" if pd.isna(last_update) else last_update.strftime("%d/%m/%Y %H:%M") + " ICT"
    observed = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh") if pd.isna(last_update) else pd.Timestamp(last_update)
    if observed.tzinfo is not None:
        observed = observed.tz_convert("Asia/Ho_Chi_Minh")
    comparison = weekly_comparison(filtered, filtered_skills, observed.date())

    # ------------------------------------------------------------------------
    # ZONE 01: COMMAND TELEMETRY HEADER & PRIMARY KPI MATRIX (4-COLUMN BENTO)
    # ------------------------------------------------------------------------
    render_section_header(
        "Ma trận tổng quan thị trường",
        "Chỉ số tuyển dụng CNTT thời gian thực truy vấn trực tiếp từ Amazon Athena",
        badge=f"LAST SYNC // {update_text}",
        icon="radar",
    )

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    with m1:
        render_kpi_card(
            "Việc làm đang hoạt động",
            f"{total_jobs:,}",
            delta="LIVE FEED",
            delta_tone="positive",
            icon="briefcase",
            caption=f"/{len(jobs):,} tổng kho",
            accent="cyan",
        )
    with m2:
        render_kpi_card(
            "Doanh nghiệp tuyển dụng",
            f"{companies_count:,}",
            icon="building",
            caption="Đơn vị có tin active",
            accent="indigo",
        )
    with m3:
        render_kpi_card(
            "Công khai mức lương",
            f"{salary_jobs_count:,}",
            delta=f"{salary_share:.1%}",
            delta_tone="positive" if salary_share >= 0.25 else "neutral",
            icon="dollar",
            caption="Có dữ liệu lương định lượng",
            accent="emerald",
        )
    with m4:
        render_kpi_card(
            "Vector kỹ năng",
            f"{unique_skills_count:,}",
            icon="cpu",
            caption="Nhóm công nghệ đặc trưng",
            accent="cyan",
        )

    # ------------------------------------------------------------------------
    # ZONE 02: ASYMMETRIC BENTO ROW A (7 : 5 MATHEMATICAL SPLIT)
    #   Left (Span 7): Temporal Posting Velocity Waveform
    #   Right (Span 5): Orbital Salary Transparency Ring
    # ------------------------------------------------------------------------
    bento_a_left, bento_a_right = st.columns([7, 5], gap="medium")

    with bento_a_left, st.container(border=True, key="bento_velocity"):
        render_section_header(
            "Gia tốc đăng tuyển theo thời gian",
            "Phân phối mật độ việc làm theo ngày đăng (Temporal Velocity)",
            badge="TIME-SERIES",
            icon="activity",
        )
        if "posted_date" in filtered.columns and not filtered["posted_date"].dropna().empty:
            trend_df = (
                filtered.dropna(subset=["posted_date"])
                .assign(day=lambda x: x["posted_date"].dt.date)
                .groupby("day")
                .size()
                .reset_index(name="jobs")
                .sort_values("day")
            )
            fig_trend = go.Figure()
            fig_trend.add_trace(
                go.Scatter(
                    x=trend_df["day"],
                    y=trend_df["jobs"],
                    mode="lines+markers",
                    line=dict(color="#00F0FF", width=2.4, shape="spline", smoothing=0.55),
                    marker=dict(size=5, color="#050810", line=dict(color="#00F0FF", width=1.8)),
                    fill="tozeroy",
                    fillcolor="rgba(0, 240, 255, 0.10)",
                    hovertemplate="<b>%{x}</b><br>TIN ĐĂNG: %{y}<extra></extra>",
                )
            )
            apply_chart_style(fig_trend, height=320)
            st.plotly_chart(fig_trend, width="stretch", config={"displayModeBar": False})
        else:
            st.info("Chưa có dữ liệu chuỗi thời gian.")

    with bento_a_right, st.container(border=True, key="bento_salary_gauge"):
        render_section_header(
            "Ma trận minh bạch lương",
            f"Công khai: {salary_jobs_count:,} · Ẩn/Thỏa thuận: {total_jobs - salary_jobs_count:,}",
            badge="COMPENSATION",
            icon="dollar",
        )
        fig_salary = go.Figure(
            go.Pie(
                values=[salary_jobs_count, max(0, total_jobs - salary_jobs_count)],
                labels=["Công khai lương", "Thỏa thuận / Ẩn"],
                hole=0.75,
                marker=dict(
                    colors=["#00F0FF", "rgba(100, 116, 139, 0.22)"],
                    line=dict(color="#050810", width=3),
                ),
                sort=False,
                textinfo="none",
                hovertemplate="<b>%{label}</b><br>SỐ LƯỢNG: %{value}<br>TỶ LỆ: %{percent}<extra></extra>",
            )
        )
        apply_chart_style(fig_salary, height=320)
        fig_salary.update_layout(
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="top",
                y=-0.04,
                xanchor="center",
                x=0.5,
                font=dict(family="Be Vietnam Pro, sans-serif", size=12.5, color="#CBD5E1"),
            ),
            margin=dict(l=8, r=8, t=8, b=40),
            annotations=[
                dict(
                    x=0.5,
                    y=0.5,
                    xref="paper",
                    yref="paper",
                    showarrow=False,
                    text=f"<b style='font-size:24px;color:#00F0FF'>{salary_share:.1%}</b><br><span style='font-size:11px;color:#94A3B8'>DISCLOSED</span>",
                    font=dict(family="JetBrains Mono, monospace"),
                )
            ],
        )
        st.plotly_chart(fig_salary, width="stretch", config={"displayModeBar": False})

    # ------------------------------------------------------------------------
    # ZONE 03: 7-DAY ROLLING COHORT DELTA MATRIX
    # ------------------------------------------------------------------------
    render_section_header(
        "Biến động chu kỳ 7 ngày (Cohort Delta)",
        f"Kỳ hiện tại: {comparison['start']:%d/%m/%Y} → {comparison['end']:%d/%m/%Y}  //  "
        f"Kỳ đối chiếu: {comparison['previous_start']:%d/%m/%Y} → {comparison['previous_end']:%d/%m/%Y}",
        badge="7D WINDOW",
        icon="clock",
    )
    w_cols = st.columns(4, gap="medium")
    for col, title, key, unit, icon, acc in (
        (w_cols[0], "Tin đăng trong kỳ", "jobs", "tin", "activity", "cyan"),
        (w_cols[1], "Doanh nghiệp mở tuyển", "companies", "đơn vị", "building", "indigo"),
        (w_cols[2], "Tin công khai lương", "salary", "tin", "dollar", "emerald"),
        (w_cols[3], "Kỹ năng xuất hiện", "skills", "kỹ năng", "cpu", "cyan"),
    ):
        val, base = comparison["current"][key], comparison["previous"][key]
        tone = "neutral" if val == base or base == 0 else ("positive" if val > base else "negative")
        with col:
            render_kpi_card(
                label=title,
                value=f"{val:,}",
                delta=change_label(val, base, unit),
                delta_tone=tone,
                icon=icon,
                caption=f"Kỳ trước: {base:,} {unit}",
                accent=acc,
            )

    # ------------------------------------------------------------------------
    # ZONE 04: ASYMMETRIC BENTO ROW B (5 : 7 INVERTED SPLIT)
    #   Left (Span 5): Top Tech-Stack Vectors
    #   Right (Span 7): Top Enterprise Hiring Concentration
    # ------------------------------------------------------------------------
    bento_b_left, bento_b_right = st.columns([5, 7], gap="medium")

    with bento_b_left, st.container(border=True, key="bento_skills"):
        render_section_header(
            "Top 10 kỹ năng công nghệ",
            "Tần suất xuất hiện cao nhất trong tập lọc",
            badge="TECH STACK",
            icon="cpu",
        )
        if not filtered_skills.empty:
            skill_df = filtered_skills["skill"].value_counts().head(10).reset_index()
            skill_df.columns = ["skill", "jobs"]
            skill_df = skill_df.sort_values("jobs", ascending=True)

            fig_skill = px.bar(
                skill_df,
                x="jobs",
                y="skill",
                orientation="h",
                text="jobs",
                color="jobs",
                color_continuous_scale=["#4F46E5", "#6366F1", "#00F0FF"],
            )
            apply_chart_style(fig_skill, height=350)
            fig_skill.update_layout(coloraxis_showscale=False)
            fig_skill.update_traces(
                textposition="outside",
                textfont=dict(family="JetBrains Mono, monospace", size=11, color="#00F0FF"),
                marker_line_width=0,
                cliponaxis=False,
                hovertemplate="<b>%{y}</b><br>SỐ TIN: %{x}<extra></extra>",
            )
            st.plotly_chart(fig_skill, width="stretch", config={"displayModeBar": False})
        else:
            st.info("Không tìm thấy dữ liệu kỹ năng.")

    with bento_b_right, st.container(border=True, key="bento_companies"):
        render_section_header(
            "Mật độ tuyển dụng theo doanh nghiệp",
            "10 tổ chức có quy mô tin đang tuyển lớn nhất",
            badge="ENTERPRISES",
            icon="building",
        )
        if "company" in filtered.columns and not filtered["company"].dropna().empty:
            comp_df = filtered["company"].fillna("Chưa xác định").value_counts().head(10).reset_index()
            comp_df.columns = ["company", "jobs"]
            comp_df = comp_df.sort_values("jobs", ascending=True)

            fig_comp = px.bar(
                comp_df,
                x="jobs",
                y="company",
                orientation="h",
                text="jobs",
                color="jobs",
                color_continuous_scale=["#312E81", "#6366F1", "#00F0FF"],
            )
            apply_chart_style(fig_comp, height=350)
            fig_comp.update_yaxes(
                tickvals=comp_df["company"],
                ticktext=wrap_chart_labels(comp_df["company"], width=34),
            )
            fig_comp.update_layout(coloraxis_showscale=False)
            fig_comp.update_traces(
                textposition="outside",
                textfont=dict(family="JetBrains Mono, monospace", size=11, color="#E2E8F0"),
                marker_line_width=0,
                cliponaxis=False,
                hovertemplate="<b>%{y}</b><br>VIỆC LÀM: %{x}<extra></extra>",
            )
            st.plotly_chart(fig_comp, width="stretch", config={"displayModeBar": False})
        else:
            st.info("Chưa có dữ liệu doanh nghiệp.")

    # ------------------------------------------------------------------------
    # ZONE 05: BALANCED DUAL-MATRIX ROW C (6 : 6 SPLIT)
    #   Left (Span 6): Regional Node Distribution
    #   Right (Span 6): Interactive Tabbed Seniority & Experience Spectrum
    # ------------------------------------------------------------------------
    bento_c_left, bento_c_right = st.columns(2, gap="medium")

    with bento_c_left, st.container(border=True, key="bento_locations"):
        render_section_header(
            "Phân bố không gian địa lý",
            "Tỷ trọng tin tuyển dụng theo trung tâm công nghệ",
            badge="GEO-NODES",
            icon="globe",
        )
        if "location" in filtered.columns and not filtered["location"].dropna().empty:
            loc_df = filtered["location"].fillna("Khác").value_counts().reset_index()
            loc_df.columns = ["location", "jobs"]
            if len(loc_df) > 5:
                top_loc = loc_df.head(5).copy()
                other_cnt = int(loc_df.iloc[5:]["jobs"].sum())
                loc_df = pd.concat(
                    [top_loc, pd.DataFrame([{"location": "Khác", "jobs": other_cnt}])],
                    ignore_index=True,
                )
            fig_loc = go.Figure(
                go.Pie(
                    values=loc_df["jobs"],
                    labels=loc_df["location"],
                    hole=0.62,
                    marker=dict(colors=PALETTE, line=dict(color="#050810", width=2.5)),
                    sort=False,
                    textinfo="percent",
                    textfont=dict(family="JetBrains Mono, monospace", size=11, color="#FFFFFF"),
                    hovertemplate="<b>%{label}</b><br>VIỆC LÀM: %{value}<br>TỶ TRỌNG: %{percent}<extra></extra>",
                )
            )
            apply_chart_style(fig_loc, height=315)
            fig_loc.update_layout(
                showlegend=True,
                legend=dict(
                    orientation="h",
                    yanchor="top",
                    y=-0.05,
                    xanchor="center",
                    x=0.5,
                    font=dict(family="Be Vietnam Pro, sans-serif", size=12.5, color="#CBD5E1"),
                ),
                margin=dict(l=8, r=8, t=8, b=46),
            )
            st.plotly_chart(fig_loc, width="stretch", config={"displayModeBar": False})
        else:
            st.info("Chưa có dữ liệu địa điểm.")

    with bento_c_right, st.container(border=True, key="bento_spectrum"):
        render_section_header(
            "Phổ thâm niên & Cấp bậc kỹ thuật",
            "Chuyển tab để phân tích theo năm kinh nghiệm hoặc cấp bậc vị trí",
            badge="SPECTRUM",
            icon="layers",
        )
        tab_exp, tab_lvl = st.tabs(["THÂM NIÊN (EXPERIENCE)", "CẤP BẬC (SENIORITY)"])

        with tab_exp:
            if "experience" in filtered.columns and not filtered["experience"].dropna().empty:
                exp_order = ["Không yêu cầu", "< 1 năm", "1 - 3 năm", "3 - 5 năm", "5+ năm", "Không xác định"]
                exp_df = (
                    filtered["experience"]
                    .fillna("Không xác định")
                    .value_counts()
                    .reindex(exp_order, fill_value=0)
                    .reset_index()
                )
                exp_df.columns = ["experience", "jobs"]
                exp_df = exp_df[exp_df["jobs"] > 0]
                fig_exp = px.bar(
                    exp_df,
                    x="experience",
                    y="jobs",
                    text="jobs",
                    color="jobs",
                    color_continuous_scale=["#4F46E5", "#00F0FF"],
                )
                apply_chart_style(fig_exp, height=265)
                fig_exp.update_layout(coloraxis_showscale=False)
                fig_exp.update_traces(
                    textposition="outside",
                    textfont=dict(family="JetBrains Mono, monospace", size=11, color="#00F0FF"),
                    marker_line_width=0,
                    cliponaxis=False,
                    hovertemplate="<b>%{x}</b><br>VIỆC LÀM: %{y}<extra></extra>",
                )
                st.plotly_chart(fig_exp, width="stretch", config={"displayModeBar": False})
            else:
                st.info("Chưa có dữ liệu kinh nghiệm.")

        with tab_lvl:
            if "level" in filtered.columns and not filtered["level"].dropna().empty:
                level_df = filtered["level"].fillna("Chưa xác định").value_counts().reset_index()
                level_df.columns = ["level", "jobs"]
                level_df = level_df.sort_values("jobs", ascending=True)
                fig_level = px.bar(
                    level_df,
                    x="jobs",
                    y="level",
                    orientation="h",
                    text="jobs",
                    color="jobs",
                    color_continuous_scale=["#6366F1", "#00F0FF"],
                )
                apply_chart_style(fig_level, height=265)
                fig_level.update_layout(coloraxis_showscale=False)
                fig_level.update_traces(
                    textposition="outside",
                    textfont=dict(family="JetBrains Mono, monospace", size=11, color="#00F0FF"),
                    marker_line_width=0,
                    cliponaxis=False,
                    hovertemplate="<b>%{y}</b><br>VIỆC LÀM: %{x}<extra></extra>",
                )
                st.plotly_chart(fig_level, width="stretch", config={"displayModeBar": False})
            else:
                st.info("Chưa có dữ liệu cấp bậc.")

    # ------------------------------------------------------------------------
    # ZONE 06: LIVE TELEMETRY DATA TERMINAL + SIDE-BY-SIDE DOSSIER INSPECTOR
    # ------------------------------------------------------------------------
    has_selection = bool(st.session_state.get("selected_job_id"))
    if has_selection:
        term_col, dossier_col = st.columns([7, 5], gap="medium")
    else:
        term_col = st.container()
        dossier_col = None

    with term_col, st.container(border=True, key="job_table"):
        render_section_header(
            "Danh sách tin tuyển dụng trực tuyến",
            "Bấm vào cột [INSPECT →] trên bất kỳ dòng nào để mở bảng Hồ sơ chi tiết ngay bên cạnh",
            badge=f"{total_jobs:,} RECORDS",
            icon="terminal",
        )
        table_columns = [
            "job_id",
            "posted_date",
            "title",
            "company",
            "location",
            "salary_text",
            "experience",
            "level",
        ]
        available_cols = [c for c in table_columns if c in filtered.columns]
        data_table = filtered[available_cols].copy()
        if "posted_date" in data_table.columns:
            data_table = data_table.sort_values("posted_date", ascending=False, kind="stable")
        data_table = data_table.reset_index(drop=True)
        data_table["_details"] = "INSPECT →"
        job_ids = data_table["job_id"].tolist()
        table_key = "market_jobs_" + hashlib.sha256("\0".join(map(str, job_ids)).encode()).hexdigest()[:16]

        st.dataframe(
            data_table.style.map(
                lambda _: "color: #00F0FF; font-family: 'JetBrains Mono', monospace; font-weight: 700;",
                subset=["_details"],
            ),
            width="stretch",
            hide_index=True,
            height=460,
            key=table_key,
            on_select=partial(open_table_job, table_key, job_ids),
            selection_mode="single-cell",
            column_config={
                "job_id": None,
                "posted_date": st.column_config.DateColumn("NGÀY ĐĂNG", format="DD/MM/YYYY", width="small"),
                "title": st.column_config.TextColumn("VỊ TRÍ TUYỂN DỤNG", width="large"),
                "company": st.column_config.TextColumn("DOANH NGHIỆP", width="medium"),
                "location": st.column_config.TextColumn("ĐỊA ĐIỂM", width="small"),
                "salary_text": st.column_config.TextColumn("MỨC LƯƠNG", width="medium"),
                "experience": st.column_config.TextColumn("KINH NGHIỆM", width="small"),
                "level": st.column_config.TextColumn("CẤP BẬC", width="small"),
                "_details": st.column_config.TextColumn("HỒ SƠ", width="small"),
            },
        )

    if dossier_col is not None:
        with dossier_col:
            render_job_details(jobs, skills)

    st.markdown(
        '<div class="hud-footer">'
        "<span>VIETNAM IT JOB MARKET ANALYTICS // SCIENTIFIC TELEMETRY INTERFACE</span>"
        "<span>SOURCE: ITVIEC · ENGINE: AWS ATHENA + S3 PARQUET</span>"
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    render_page()
