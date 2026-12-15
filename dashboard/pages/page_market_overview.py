"""Market Overview — Clean, Minimal Light BI Dashboard."""
from functools import partial
import hashlib
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analytics.analytics_job_role_group import attach_job_role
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
    lucide_svg,
    render_kpi_card,
    render_section_header,
    wrap_chart_labels,
)

AWS_REGION = "ap-southeast-1"
os.environ.setdefault("AWS_REGION", AWS_REGION)
os.environ.setdefault("AWS_DEFAULT_REGION", AWS_REGION)


def reset_market_filters():
    for name in ("job_role", "location", "level", "experience", "company"):
        st.session_state[f"market_filter_{name}"] = []
    st.session_state.market_filter_keyword = ""
    st.session_state.market_filter_salary = False


@st.fragment
def _render_job_listings_section(filtered, jobs, skills):
    """Isolated fragment: clicking a row or saving/applying/closing never redraws the charts above."""
    has_selection = bool(st.session_state.get("selected_job_id"))
    if has_selection:
        term_col, dossier_col = st.columns([7, 5], gap="medium")
    else:
        term_col = st.container()
        dossier_col = None

    with term_col, st.container(border=True, key="job_table"):
        render_section_header("Danh sách tin tuyển dụng", icon="list")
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
        data_table["_details"] = "Xem chi tiết →"
        job_ids = data_table["job_id"].tolist()
        table_key = "market_jobs_" + hashlib.sha256("\0".join(map(str, job_ids)).encode()).hexdigest()[:16]

        visible_order = [c for c in available_cols if c != "job_id"] + ["_details"]

        st.dataframe(
            data_table.style.map(
                lambda _: "color: #2563EB; font-weight: 600;",
                subset=["_details"],
            ),
            use_container_width=True,
            hide_index=True,
            height=460,
            key=table_key,
            column_order=visible_order,
            on_select=partial(open_table_job, table_key, job_ids),
            selection_mode="single-cell",
            column_config={
                "job_id": None,
                "posted_date": st.column_config.DateColumn("Ngày đăng", format="DD/MM/YYYY", width="small"),
                "title": st.column_config.TextColumn("Vị trí tuyển dụng", width="medium"),
                "company": st.column_config.TextColumn("Doanh nghiệp", width="medium"),
                "location": st.column_config.TextColumn("Địa điểm", width="small"),
                "salary_text": st.column_config.TextColumn("Mức lương", width="small"),
                "experience": st.column_config.TextColumn("Kinh nghiệm", width="small"),
                "level": st.column_config.TextColumn("Cấp bậc", width="small"),
                "_details": st.column_config.TextColumn("Chi tiết", width="small"),
            },
        )

    if dossier_col is not None:
        with dossier_col:
            render_job_details(jobs, skills)


@profiled("page.dashboard")
def render_page():
    try:
        jobs = attach_job_role(filter_public_jobs(load_jobs()))
        skills = load_skills()
    except ModerationError as error:
        st.error(message_vi(error))
        st.stop()
    except Exception:
        st.error("Lỗi khi kết nối hoặc truy vấn dữ liệu từ AWS Athena.")
        st.caption("Kiểm tra kết nối AWS (`aws login`) hoặc liên hệ quản trị viên.")
        st.stop()

    # ------------------------------------------------------------------------
    # SIDEBAR FILTERS
    # ------------------------------------------------------------------------
    def get_unique_options(column):
        if column not in jobs.columns or jobs[column].empty:
            return []
        return sorted(str(v) for v in jobs[column].dropna().unique().tolist() if str(v).strip())

    active_count = sum([
        bool(str(st.session_state.get("market_filter_keyword", "")).strip()),
        bool(st.session_state.get("market_filter_job_role")),
        bool(st.session_state.get("market_filter_location")),
        bool(st.session_state.get("market_filter_level")),
        bool(st.session_state.get("market_filter_experience")),
        bool(st.session_state.get("market_filter_company")),
        bool(st.session_state.get("market_filter_salary")),
    ])
    count_badge = f'<span class="bi-sidebar-count">{active_count} đang lọc</span>' if active_count else ""
    filter_icon = lucide_svg("filter", size=15, color="#FFFFFF")
    st.sidebar.markdown(
        f'<div class="bi-sidebar-title"><span class="bi-sidebar-title-left">{filter_icon}<span>Bộ lọc tìm kiếm</span></span>{count_badge}</div>',
        unsafe_allow_html=True,
    )
    with st.sidebar.form("market_filters_form", border=False):
        keyword = st.text_input(
            "Từ khóa",
            placeholder="Vị trí hoặc doanh nghiệp...",
            key="market_filter_keyword",
        )
        selected_job_role = st.multiselect(
            "Vị trí công việc",
            get_unique_options("job_role"),
            key="market_filter_job_role",
            placeholder="Tất cả vị trí",
        )
        selected_location = st.multiselect(
            "Địa điểm",
            get_unique_options("location"),
            key="market_filter_location",
            placeholder="Tất cả địa điểm",
        )
        selected_level = st.multiselect(
            "Cấp bậc",
            get_unique_options("level"),
            key="market_filter_level",
            placeholder="Tất cả cấp bậc",
        )
        selected_experience = st.multiselect(
            "Kinh nghiệm",
            get_unique_options("experience"),
            key="market_filter_experience",
            placeholder="Tất cả mức kinh nghiệm",
        )
        selected_company = st.multiselect(
            "Doanh nghiệp",
            get_unique_options("company"),
            key="market_filter_company",
            placeholder="Tất cả doanh nghiệp",
        )
        st.form_submit_button("Áp dụng bộ lọc", type="primary", use_container_width=True)

    salary_only = st.sidebar.toggle("Chỉ tin công khai lương", key="market_filter_salary")

    st.sidebar.button(
        "Đặt lại bộ lọc",
        key="reset_market_filters",
        on_click=reset_market_filters,
        use_container_width=True,
    )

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
    if selected_job_role and "job_role" in filtered.columns:
        filtered = filtered[filtered["job_role"].isin(selected_job_role)]

    if filtered.empty:
        with st.container(border=True, key="hud_panel_empty_market"):
            st.info("Không có tin tuyển dụng phù hợp với bộ lọc hiện tại.")
            st.button(
                "Đặt lại bộ lọc",
                key="reset_empty_filters",
                on_click=reset_market_filters,
                type="primary",
            )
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
    observed = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh") if pd.isna(last_update) else pd.Timestamp(last_update)
    if observed.tzinfo is not None:
        observed = observed.tz_convert("Asia/Ho_Chi_Minh")
    comparison = weekly_comparison(filtered, filtered_skills, observed.date())

    # ------------------------------------------------------------------------
    # 1. TỔNG QUAN THỊ TRƯỜNG (4 KPI CARDS)
    # ------------------------------------------------------------------------
    render_section_header("Tổng quan thị trường")

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    with m1:
        render_kpi_card(
            "Việc làm đang mở tuyển",
            f"{total_jobs:,}",
            icon="briefcase",
            accent="blue",
        )
    with m2:
        render_kpi_card(
            "Doanh nghiệp tuyển dụng",
            f"{companies_count:,}",
            icon="building",
            accent="indigo",
        )
    with m3:
        render_kpi_card(
            "Công khai mức lương",
            f"{salary_jobs_count:,}",
            delta=f"{salary_share:.1%}",
            delta_tone="positive" if salary_share >= 0.25 else "neutral",
            icon="dollar",
            accent="emerald",
        )
    with m4:
        render_kpi_card(
            "Nhóm kỹ năng",
            f"{unique_skills_count:,}",
            icon="cpu",
            accent="sky",
        )

    st.write("")

    # ------------------------------------------------------------------------
    # 2. BIẾN ĐỘNG 7 NGÀY GẦN NHẤT
    # ------------------------------------------------------------------------
    render_section_header("Biến động 7 ngày gần nhất")
    w_cols = st.columns(4, gap="medium")
    for col, title, key, unit, icon, acc in (
        (w_cols[0], "Tin đăng mới", "jobs", "tin", "activity", "blue"),
        (w_cols[1], "Doanh nghiệp mở tuyển", "companies", "đơn vị", "building", "indigo"),
        (w_cols[2], "Tin công khai lương", "salary", "tin", "dollar", "emerald"),
        (w_cols[3], "Kỹ năng xuất hiện", "skills", "kỹ năng", "cpu", "sky"),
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
                accent=acc,
            )

    st.write("")

    # ------------------------------------------------------------------------
    # 3. XU HƯỚNG ĐĂNG TUYỂN THEO NGÀY & TỶ LỆ CÔNG KHAI MỨC LƯƠNG
    # ------------------------------------------------------------------------
    bento_a_left, bento_a_right = st.columns([7, 5], gap="medium")

    with bento_a_left, st.container(border=True, key="bento_velocity"):
        render_section_header("Xu hướng đăng tuyển theo ngày", icon="activity")
        if "posted_date" in filtered.columns and not filtered["posted_date"].dropna().empty:
            trend_df = (
                filtered.dropna(subset=["posted_date"])
                .assign(day=lambda x: x["posted_date"].dt.date)
                .groupby("day")
                .size()
                .reset_index(name="jobs")
                .sort_values("day")
            )
            max_y = max(int(trend_df["jobs"].max()), 1)
            y_pad_bottom = -max(0.5, max_y * 0.05)
            y_pad_top = max_y * 1.15

            fig_trend = go.Figure()
            fig_trend.add_trace(
                go.Scatter(
                    x=trend_df["day"],
                    y=trend_df["jobs"],
                    mode="lines+markers",
                    line=dict(color="#2563EB", width=2.6, shape="linear"),
                    marker=dict(size=6, color="#FFFFFF", line=dict(color="#2563EB", width=2)),
                    fill="tozeroy",
                    fillcolor="rgba(37, 99, 235, 0.14)",
                    cliponaxis=False,
                    hovertemplate="<b>%{x|%d/%m/%Y}</b><br>Số tin: <b>%{y:,}</b><extra></extra>",
                )
            )
            apply_chart_style(fig_trend, height=325)
            fig_trend.update_layout(margin=dict(l=42, r=20, t=12, b=42))
            fig_trend.update_xaxes(
                showgrid=False,
                showline=True,
                linecolor="#E2E8F0",
                ticks="outside",
                tickcolor="#CBD5E1",
                tickformat="%d/%m/%Y",
                nticks=7,
                automargin=True,
            )
            fig_trend.update_yaxes(
                showgrid=True,
                gridcolor="#F1F5F9",
                showline=True,
                linecolor="#E2E8F0",
                zeroline=True,
                zerolinecolor="#E2E8F0",
                ticks="outside",
                tickcolor="#CBD5E1",
                range=[y_pad_bottom, y_pad_top],
                automargin=True,
            )
            st.plotly_chart(
                fig_trend,
                use_container_width=True,
                theme=None,
                config={"displayModeBar": False},
            )
        else:
            st.info("Chưa có dữ liệu ngày đăng.")

    with bento_a_right, st.container(border=True, key="bento_salary_gauge"):
        hidden_salary_count = max(0, total_jobs - salary_jobs_count)
        render_section_header("Tỷ lệ công khai mức lương", icon="dollar")
        fig_salary = go.Figure(
            go.Pie(
                values=[salary_jobs_count, hidden_salary_count],
                labels=["Công khai lương", "Thỏa thuận / Ẩn"],
                hole=0.68,
                domain=dict(x=[0.08, 0.92], y=[0.14, 0.96]),
                marker=dict(
                    colors=["#059669", "#E2E8F0"],
                    line=dict(color="#FFFFFF", width=3),
                ),
                sort=False,
                textinfo="none",
                hovertemplate="<b>%{label}</b><br>Số lượng: <b>%{value:,}</b> tin (%{percent})<extra></extra>",
            )
        )
        apply_chart_style(fig_salary, height=325)
        fig_salary.update_layout(
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="top",
                y=0.05,
                xanchor="center",
                x=0.5,
                font=dict(family="Be Vietnam Pro, Inter, sans-serif", size=12.5, color="#334155"),
            ),
            margin=dict(l=16, r=16, t=12, b=32),
            annotations=[
                dict(
                    x=0.5,
                    y=0.55,
                    xref="paper",
                    yref="paper",
                    showarrow=False,
                    text=(
                        f"<b style='font-size:26px;color:#059669'>{salary_share:.1%}</b>"
                        "<br><span style='font-size:12px;color:#64748B'>Công khai</span>"
                    ),
                    font=dict(family="Be Vietnam Pro, Inter, sans-serif"),
                )
            ],
        )
        st.plotly_chart(
            fig_salary,
            use_container_width=True,
            theme=None,
            config={"displayModeBar": False},
        )

    st.write("")

    # ------------------------------------------------------------------------
    # 4. TOP 10 CÔNG VIỆC ĐƯỢC TUYỂN NHIỀU NHẤT
    # ------------------------------------------------------------------------
    with st.container(border=True, key="bento_top_roles"):
        render_section_header("Top 10 công việc được tuyển nhiều nhất", icon="briefcase")
        if "job_role" in filtered.columns and not filtered["job_role"].dropna().empty:
            role_counts = filtered["job_role"].value_counts()
            role_top = role_counts[role_counts.index != "Khác"].head(10).reset_index()
            if role_top.empty:
                role_top = role_counts.head(10).reset_index()
            role_top.columns = ["job_role", "jobs"]
            role_top = role_top.sort_values("jobs", ascending=True)
            max_role_x = max(int(role_top["jobs"].max()), 1)
            role_top["label"] = role_top["jobs"].map(
                lambda cnt: f"{int(cnt):,} ({cnt / total_jobs:.1%})" if total_jobs else f"{int(cnt):,}"
            )

            fig_roles = px.bar(
                role_top,
                x="jobs",
                y="job_role",
                orientation="h",
                text="label",
                color="jobs",
                color_continuous_scale=["#7DD3FC", "#0EA5E9", "#0369A1"],
            )
            apply_chart_style(fig_roles, height=360)
            fig_roles.update_layout(
                coloraxis_showscale=False,
                margin=dict(l=20, r=76, t=10, b=26),
                bargap=0.28,
            )
            fig_roles.update_xaxes(range=[0, max_role_x * 1.22])
            fig_roles.update_traces(
                marker_line_width=0,
                textposition="outside",
                textfont=dict(family="Be Vietnam Pro, Inter, sans-serif", size=12, color="#1E293B"),
                cliponaxis=False,
                hovertemplate="<b>%{y}</b><br>Số tin: <b>%{x:,}</b><extra></extra>",
            )
            st.plotly_chart(
                fig_roles,
                use_container_width=True,
                theme=None,
                config={"displayModeBar": False},
            )
        else:
            st.info("Chưa có dữ liệu vị trí công việc.")

    st.write("")

    # ------------------------------------------------------------------------
    # 5. TOP KỸ NĂNG & TOP DOANH NGHIỆP
    # ------------------------------------------------------------------------
    bento_b_left, bento_b_right = st.columns([5, 7], gap="medium")

    with bento_b_left, st.container(border=True, key="bento_skills"):
        render_section_header("Top 10 kỹ năng yêu cầu nhiều nhất", icon="cpu")
        if not filtered_skills.empty:
            skill_df = filtered_skills["skill"].value_counts().head(10).reset_index()
            skill_df.columns = ["skill", "jobs"]
            skill_df = skill_df.sort_values("jobs", ascending=True)
            max_skill_x = max(int(skill_df["jobs"].max()), 1)

            fig_skill = px.bar(
                skill_df,
                x="jobs",
                y="skill",
                orientation="h",
                text="jobs",
                color="jobs",
                color_continuous_scale=["#93C5FD", "#3B82F6", "#1D4ED8"],
            )
            apply_chart_style(fig_skill, height=365)
            fig_skill.update_layout(
                coloraxis_showscale=False,
                margin=dict(l=16, r=38, t=10, b=26),
                bargap=0.28,
            )
            fig_skill.update_xaxes(range=[0, max_skill_x * 1.18])
            fig_skill.update_traces(
                marker_line_width=0,
                textposition="outside",
                textfont=dict(family="Be Vietnam Pro, Inter, sans-serif", size=12, color="#1E293B"),
                cliponaxis=False,
                hovertemplate="<b>%{y}</b><br>Số tin: <b>%{x:,}</b><extra></extra>",
            )
            st.plotly_chart(
                fig_skill,
                use_container_width=True,
                theme=None,
                config={"displayModeBar": False},
            )
        else:
            st.info("Không tìm thấy dữ liệu kỹ năng.")

    with bento_b_right, st.container(border=True, key="bento_companies"):
        render_section_header("Top doanh nghiệp tuyển nhiều nhất", icon="building")
        if "company" in filtered.columns and not filtered["company"].dropna().empty:
            comp_df = filtered["company"].fillna("Chưa xác định").value_counts().head(10).reset_index()
            comp_df.columns = ["company", "jobs"]
            comp_df = comp_df.sort_values("jobs", ascending=True)
            max_comp_x = max(int(comp_df["jobs"].max()), 1)

            fig_comp = px.bar(
                comp_df,
                x="jobs",
                y="company",
                orientation="h",
                text="jobs",
                color="jobs",
                color_continuous_scale=["#C7D2FE", "#6366F1", "#4338CA"],
            )
            apply_chart_style(fig_comp, height=365)
            fig_comp.update_yaxes(
                tickvals=comp_df["company"],
                ticktext=wrap_chart_labels(comp_df["company"], width=32),
                automargin=True,
            )
            fig_comp.update_xaxes(range=[0, max_comp_x * 1.18])
            fig_comp.update_layout(
                coloraxis_showscale=False,
                margin=dict(l=16, r=38, t=10, b=26),
                bargap=0.28,
            )
            fig_comp.update_traces(
                marker_line_width=0,
                textposition="outside",
                textfont=dict(family="Be Vietnam Pro, Inter, sans-serif", size=12, color="#1E293B"),
                cliponaxis=False,
                hovertemplate="<b>%{y}</b><br>Số tin: <b>%{x:,}</b><extra></extra>",
            )
            st.plotly_chart(
                fig_comp,
                use_container_width=True,
                theme=None,
                config={"displayModeBar": False},
            )
        else:
            st.info("Chưa có dữ liệu doanh nghiệp.")

    st.write("")

    # ------------------------------------------------------------------------
    # 5. PHÂN BỐ KHU VỰC & PHÂN BỐ KINH NGHIỆM / CẤP BẬC
    # ------------------------------------------------------------------------
    bento_c_left, bento_c_right = st.columns(2, gap="medium")

    with bento_c_left, st.container(border=True, key="bento_locations"):
        render_section_header("Phân bố việc làm theo khu vực", icon="globe")
        if "location" in filtered.columns and not filtered["location"].dropna().empty:
            raw_loc = filtered["location"].fillna("Khác").astype(str).str.strip().replace("", "Khác")
            loc_counts = raw_loc.value_counts()
            non_other = loc_counts[loc_counts.index != "Khác"]
            top_non_other = non_other.head(5)
            other_total = int(loc_counts.get("Khác", 0)) + int(non_other.iloc[5:].sum())

            loc_rows = [{"location": idx, "jobs": int(cnt)} for idx, cnt in top_non_other.items()]
            if other_total > 0:
                loc_rows.append({"location": "Khác", "jobs": other_total})
            loc_df = pd.DataFrame(loc_rows)

            loc_sum = max(int(loc_df["jobs"].sum()), 1)
            shares = loc_df["jobs"] / loc_sum
            inside_texts = [f"{share:.1%}" if share >= 0.055 else "" for share in shares]
            legend_labels = [
                f"{row.location} ({row.jobs:,} · {row.jobs / loc_sum:.1%})"
                for row in loc_df.itertuples()
            ]

            fig_loc = go.Figure(
                go.Pie(
                    values=loc_df["jobs"],
                    labels=legend_labels,
                    customdata=loc_df["location"],
                    hole=0.60,
                    domain=dict(x=[0.0, 0.48], y=[0.06, 0.94]),
                    marker=dict(colors=PALETTE, line=dict(color="#FFFFFF", width=2.5)),
                    sort=False,
                    text=inside_texts,
                    textinfo="text",
                    textposition="inside",
                    insidetextorientation="horizontal",
                    textfont=dict(family="Be Vietnam Pro, Inter, sans-serif", size=11.5, color="#FFFFFF"),
                    hovertemplate=(
                        "<b>%{customdata}</b><br>"
                        "Số lượng: <b>%{value:,}</b> tin (%{percent})<extra></extra>"
                    ),
                )
            )
            apply_chart_style(fig_loc, height=330)
            fig_loc.update_layout(
                showlegend=True,
                legend=dict(
                    orientation="v",
                    yanchor="middle",
                    y=0.5,
                    xanchor="left",
                    x=0.52,
                    itemwidth=30,
                    font=dict(family="Be Vietnam Pro, Inter, sans-serif", size=12.5, color="#334155"),
                ),
                margin=dict(l=12, r=12, t=12, b=12),
                annotations=[
                    dict(
                        x=0.24,
                        y=0.5,
                        xref="paper",
                        yref="paper",
                        xanchor="center",
                        yanchor="middle",
                        showarrow=False,
                        text=(
                            f"<b style='font-size:20px;color:#0F172A'>{loc_sum:,}</b>"
                            "<br><span style='font-size:11.5px;color:#64748B'>Việc làm</span>"
                        ),
                        font=dict(family="Be Vietnam Pro, Inter, sans-serif"),
                    )
                ],
            )
            st.plotly_chart(
                fig_loc,
                use_container_width=True,
                theme=None,
                config={"displayModeBar": False},
            )
        else:
            st.info("Chưa có dữ liệu địa điểm.")

    with bento_c_right, st.container(border=True, key="bento_spectrum"):
        render_section_header("Phân bố theo kinh nghiệm & Cấp bậc", icon="layers")
        tab_exp, tab_lvl = st.tabs(["Kinh nghiệm", "Cấp bậc"])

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
                max_exp_y = max(int(exp_df["jobs"].max()), 1)

                fig_exp = px.bar(
                    exp_df,
                    x="experience",
                    y="jobs",
                    text="jobs",
                )
                apply_chart_style(fig_exp, height=280)
                fig_exp.update_layout(
                    margin=dict(l=32, r=16, t=20, b=32),
                    bargap=0.34,
                )
                fig_exp.update_xaxes(showgrid=False)
                fig_exp.update_yaxes(
                    showgrid=True,
                    gridcolor="#F1F5F9",
                    range=[0, max_exp_y * 1.22],
                )
                fig_exp.update_traces(
                    marker_color="#0284C7",
                    marker_line_width=0,
                    textposition="outside",
                    textfont=dict(family="Be Vietnam Pro, Inter, sans-serif", size=12, color="#1E293B"),
                    cliponaxis=False,
                    hovertemplate="<b>%{x}</b><br>Số tin: <b>%{y:,}</b><extra></extra>",
                )
                st.plotly_chart(
                    fig_exp,
                    use_container_width=True,
                    theme=None,
                    config={"displayModeBar": False},
                )
            else:
                st.info("Chưa có dữ liệu kinh nghiệm.")

        with tab_lvl:
            if "level" in filtered.columns and not filtered["level"].dropna().empty:
                level_df = filtered["level"].fillna("Chưa xác định").value_counts().reset_index()
                level_df.columns = ["level", "jobs"]
                level_df = level_df.sort_values("jobs", ascending=True)
                max_lvl_x = max(int(level_df["jobs"].max()), 1)

                fig_level = px.bar(
                    level_df,
                    x="jobs",
                    y="level",
                    orientation="h",
                    text="jobs",
                )
                apply_chart_style(fig_level, height=280)
                fig_level.update_layout(
                    margin=dict(l=16, r=38, t=12, b=28),
                    bargap=0.30,
                )
                fig_level.update_xaxes(range=[0, max_lvl_x * 1.18])
                fig_level.update_traces(
                    marker_color="#4F46E5",
                    marker_line_width=0,
                    textposition="outside",
                    textfont=dict(family="Be Vietnam Pro, Inter, sans-serif", size=12, color="#1E293B"),
                    cliponaxis=False,
                    hovertemplate="<b>%{y}</b><br>Số tin: <b>%{x:,}</b><extra></extra>",
                )
                st.plotly_chart(
                    fig_level,
                    use_container_width=True,
                    theme=None,
                    config={"displayModeBar": False},
                )
            else:
                st.info("Chưa có dữ liệu cấp bậc.")

    st.write("")

    # ------------------------------------------------------------------------
    # 6. DANH SÁCH TIN TUYỂN DỤNG (ISOLATED FRAGMENT)
    # ------------------------------------------------------------------------
    _render_job_listings_section(filtered, jobs, skills)


if __name__ == "__main__":
    render_page()
