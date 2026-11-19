from time_utils import latest_observation
import os
import hashlib
from functools import partial

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from job_components import render_job_details, open_table_job
from ui_labels import message_vi
from render_context import profiled
from job_data import load_jobs, load_skills
from moderation_store import filter_public_jobs, ModerationError

AWS_REGION = "ap-southeast-1"
ATHENA_DATABASE = "vn_it_job_market"
ATHENA_OUTPUT = (
    "s3://vn-it-job-market-data-381924757765-ap-southeast-1-an/"
    "control/athena-results/"
)

os.environ.setdefault("AWS_REGION", AWS_REGION)
os.environ.setdefault("AWS_DEFAULT_REGION", AWS_REGION)


from design_system import apply_chart_style, section_header as render_section_header, PALETTE, wrap_chart_labels
from weekly_metrics import filter_jobs, weekly_comparison, change_label


def reset_market_filters():
    for name in ("location", "level", "experience", "company"):
        st.session_state[f"market_filter_{name}"] = []
    st.session_state.market_filter_keyword = ""
    st.session_state.market_filter_salary = False


@profiled("page.dashboard")
def render_page():
    st.title("Tổng quan thị trường")
    with st.container(key="market_description"):
        st.caption("Khám phá xu hướng tuyển dụng, kỹ năng và cơ hội nghề nghiệp CNTT tại Việt Nam.")
    try:
        with st.spinner("Đang tải dữ liệu..."):
            jobs = filter_public_jobs(load_jobs())
            skills = load_skills()
    except ModerationError as error:
        st.error(message_vi(error))
        st.stop()
    except Exception as error:
        st.error("Lỗi khi kết nối hoặc truy vấn dữ liệu từ AWS Athena.")
        st.caption("Kiểm tra kết nối AWS hoặc liên hệ quản trị viên.")
        st.stop()

    st.sidebar.subheader("Bộ lọc thị trường")

    def get_unique_options(column):
        if column not in jobs.columns or jobs[column].empty:
            return []
        return sorted(
            str(v) for v in jobs[column].dropna().unique().tolist() if str(v).strip()
        )


    keyword = st.sidebar.text_input("Từ khóa", placeholder="Vị trí hoặc công ty", key="market_filter_keyword")
    selected_location = st.sidebar.multiselect("Địa điểm", get_unique_options("location"), key="market_filter_location", placeholder="Tất cả địa điểm")
    selected_level = st.sidebar.multiselect("Cấp bậc", get_unique_options("level"), key="market_filter_level", placeholder="Tất cả cấp bậc")
    selected_experience = st.sidebar.multiselect("Kinh nghiệm", get_unique_options("experience"), key="market_filter_experience", placeholder="Tất cả kinh nghiệm")
    selected_company = st.sidebar.multiselect("Công ty", get_unique_options("company"), key="market_filter_company", placeholder="Tất cả công ty")
    salary_only = st.sidebar.toggle("Chỉ tin có mức lương", key="market_filter_salary")
    st.sidebar.button("Xóa bộ lọc", key="reset_market_filters", on_click=reset_market_filters, use_container_width=True)

    filtered = jobs.copy()

    if filtered.empty:
        st.warning("Không có dữ liệu trong cơ sở dữ liệu.")
        st.stop()

    selections = dict(keyword=keyword, location=selected_location, level=selected_level,
                      experience=selected_experience, company=selected_company, salary_only=salary_only)
    filtered = filter_jobs(jobs, **selections)

    if filtered.empty:
        st.info("Không có dữ liệu phù hợp với bộ lọc hiện tại.")
        st.button("Xóa bộ lọc", key="reset_empty_filters", on_click=reset_market_filters)
        render_job_details(jobs)
        st.stop()

    filtered_ids = set(filtered["job_id"].dropna().tolist())
    filtered_skills = skills[skills["job_id"].isin(filtered_ids)] if not skills.empty else pd.DataFrame(columns=["job_id", "skill"])

    total_jobs = len(filtered)
    companies_count = filtered["company"].nunique() if "company" in filtered.columns else 0
    salary_jobs_count = int(filtered["salary_available"].sum()) if "salary_available" in filtered.columns else 0
    unique_skills_count = filtered_skills["skill"].nunique() if not filtered_skills.empty else 0

    last_update = latest_observation(jobs)
    update_text = "Chưa có dữ liệu" if pd.isna(last_update) else last_update.strftime("%d/%m/%Y %H:%M") + " (giờ Việt Nam)"

    dataset_update = latest_observation(jobs)
    observed = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh") if pd.isna(dataset_update) else pd.Timestamp(dataset_update)
    if observed.tzinfo is not None:
        observed = observed.tz_convert("Asia/Ho_Chi_Minh")
    day = observed.date()
    comparison = weekly_comparison(filtered, filtered_skills, day)

    st.caption(f"Dữ liệu cập nhật: {update_text}")

    with st.container(key="market_kpis"):
        k1, k2, k4, k5 = st.columns(4)
        k1.metric("Việc làm đang hoạt động", f"{total_jobs:,}")
        k2.metric("Doanh nghiệp", f"{companies_count:,}")
        k4.metric("Công khai mức lương", f"{salary_jobs_count:,}")
        k5.metric("Kỹ năng", f"{unique_skills_count:,}")

    st.subheader("So sánh tuyển dụng theo tuần")
    st.caption(f"7 ngày gần nhất: {comparison['start']:%d/%m/%Y} – {comparison['end']:%d/%m/%Y} · "
               f"7 ngày liền trước: {comparison['previous_start']:%d/%m/%Y} – {comparison['previous_end']:%d/%m/%Y}")
    with st.container(key="weekly_kpis"):
        columns = st.columns(4)
        for column, name, key, unit, explanation in (
            (columns[0], "Tin đăng mới", "jobs", "tin", "Số tin đăng trong mỗi khoảng 7 ngày."),
            (columns[1], "Doanh nghiệp có tin đăng", "companies", "doanh nghiệp", "Số doanh nghiệp duy nhất có tin đăng trong kỳ; không phải doanh nghiệp mới thành lập."),
            (columns[2], "Tin công khai lương", "salary", "tin", "Số tin đăng trong kỳ có thông tin lương dạng số."),
            (columns[3], "Kỹ năng được yêu cầu", "skills", "kỹ năng", "Số kỹ năng khác nhau trong các tin đăng của kỳ; không phải tổng số lượt yêu cầu.")):
            value, baseline = comparison["current"][key], comparison["previous"][key]
            column.metric(name, f"{value:,}", delta=change_label(value, baseline, unit),
                          delta_color="off" if value == baseline or baseline == 0 else "normal", help=explanation)
            column.caption(f"Kỳ trước: {baseline:,} {unit}")
    st.caption("So sánh theo ngày đăng của các tin hiện còn trong dữ liệu, áp dụng cùng bộ lọc. "
               "Không tính các tin đã biến mất hoặc bị gỡ; ngày chốt dữ liệu có thể chưa kết thúc.")
    if comparison["missing_dates"] or comparison["future_dates"]:
        st.caption(f"Loại khỏi so sánh: {comparison['missing_dates']} tin thiếu ngày đăng hợp lệ, "
                   f"{comparison['future_dates']} tin có ngày đăng sau mốc dữ liệu.")


    with st.container(key="market_charts"):
        chart_columns = st.columns(3, gap="medium")

        with chart_columns[0], st.container(border=True, key="chart_trend"):
            render_section_header("Xu hướng việc làm", "Số việc làm theo ngày đăng")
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
                        mode="lines",
                        line=dict(color=PALETTE[0], width=3, shape="linear"),
                        fill="tozeroy",
                        fillcolor="rgba(29, 78, 216, 0.14)",
                        hovertemplate="<b>%{x}</b><br>Số tin: %{y}<extra></extra>",
                    )
                )
                apply_chart_style(fig_trend, height=350)
                st.plotly_chart(fig_trend, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("Chưa có dữ liệu ngày đăng.")

        with chart_columns[1], st.container(border=True, key="chart_skills"):
            render_section_header("Kỹ năng được yêu cầu nhiều nhất", "Tần suất yêu cầu kỹ năng")
            if not filtered_skills.empty:
                skill_df = (
                    filtered_skills["skill"]
                    .value_counts()
                    .head(10)
                    .reset_index()
                )
                skill_df.columns = ["skill", "jobs"]
                skill_df = skill_df.sort_values("jobs", ascending=True)

                fig_skill = px.bar(
                    skill_df,
                    x="jobs",
                    y="skill",
                    orientation="h",
                    labels={"jobs": "Số việc làm", "company": "Công ty", "skill": "Kỹ năng", "level": "Cấp bậc"},
                    text="jobs",
                    color="jobs",
                    color_continuous_scale=["#3B82F6", "#1E40AF"],
                )
                apply_chart_style(fig_skill, height=350)
                fig_skill.update_layout(coloraxis_showscale=False)
                fig_skill.update_traces(textposition="outside", cliponaxis=False)
                st.plotly_chart(fig_skill, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("Không tìm thấy dữ liệu kỹ năng.")

        with chart_columns[2], st.container(border=True, key="chart_locations"):
            render_section_header("Phân bố địa điểm", "5 địa điểm chính và nhóm còn lại")
            if "location" in filtered.columns and not filtered["location"].dropna().empty:
                loc_df = filtered["location"].fillna("Khác").value_counts().reset_index()
                loc_df.columns = ["location", "jobs"]
                if len(loc_df) > 5:
                    top_loc = loc_df.head(5).copy()
                    other_cnt = int(loc_df.iloc[5:]["jobs"].sum())
                    loc_df = pd.concat([top_loc, pd.DataFrame([{"location": "Khác", "jobs": other_cnt}])], ignore_index=True)

                fig_loc = px.pie(loc_df, values="jobs", names="location",
                    labels={"jobs": "Số việc làm", "location": "Địa điểm"},
                    color_discrete_sequence=PALETTE)
                apply_chart_style(fig_loc, height=350)
                fig_loc.update_layout(showlegend=True, legend=dict(
                    orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),
                    margin=dict(l=8, r=8, t=8, b=64))
                location_total = loc_df["jobs"].sum()
                location_labels = [f"{count / location_total:.1%}" if count / location_total >= 0.05 else ""
                                   for count in loc_df["jobs"]]
                fig_loc.update_traces(textposition="inside", textinfo="text", text=location_labels,
                    insidetextorientation="auto", sort=False,
                    marker=dict(line=dict(color="#FFFFFF", width=2)),
                    hovertemplate="%{label}<br>Số việc làm: %{value}<br>Tỷ lệ: %{percent}<extra></extra>")
                st.plotly_chart(fig_loc, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("Chưa có dữ liệu địa điểm.")


        chart_columns = st.columns(3, gap="medium")
        with chart_columns[0], st.container(border=True, key="chart_companies"):
            render_section_header("Doanh nghiệp tuyển dụng nhiều nhất", "10 doanh nghiệp theo số việc làm")
            if "company" in filtered.columns and not filtered["company"].dropna().empty:
                comp_df = (
                    filtered["company"]
                    .fillna("Chưa có dữ liệu")
                    .value_counts()
                    .head(10)
                    .reset_index()
                )
                comp_df.columns = ["company", "jobs"]
                comp_df = comp_df.sort_values("jobs", ascending=True)

                fig_comp = px.bar(
                    comp_df,
                    x="jobs",
                    y="company",
                    orientation="h",
                    labels={"jobs": "Số việc làm", "company": "Công ty", "skill": "Kỹ năng", "level": "Cấp bậc"},
                    text="jobs",
                    color="jobs",
                    color_continuous_scale=["#3B82F6", "#1E40AF"],
                )
                apply_chart_style(fig_comp, height=350)
                fig_comp.update_yaxes(tickvals=comp_df["company"], ticktext=wrap_chart_labels(comp_df["company"], width=32))
                fig_comp.update_layout(coloraxis_showscale=False)
                fig_comp.update_traces(textposition="outside", cliponaxis=False)
                st.plotly_chart(fig_comp, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("Chưa có dữ liệu công ty.")

        with chart_columns[1], st.container(border=True, key="chart_experience"):
            render_section_header("Phân bố kinh nghiệm", "Số việc làm theo kinh nghiệm")
            if "experience" in filtered.columns and not filtered["experience"].dropna().empty:
                exp_order = ["Không yêu cầu", "< 1 năm", "1 - 3 năm", "3 - 5 năm", "5+ năm", "Không xác định"]
                exp_df = filtered["experience"].fillna("Không xác định").value_counts().reindex(exp_order, fill_value=0).reset_index()
                exp_df.columns = ["experience", "jobs"]
                exp_df = exp_df[exp_df["jobs"] > 0]

                fig_exp = px.bar(
                    exp_df,
                    x="experience",
                    y="jobs",
                    labels={"experience": "Kinh nghiệm", "jobs": "Số việc làm"},
                    text="jobs",
                    color="jobs",
                    color_continuous_scale=["#1E40AF", "#3B82F6"],
                )
                apply_chart_style(fig_exp, height=350)
                fig_exp.update_layout(coloraxis_showscale=False)
                fig_exp.update_traces(textposition="outside", cliponaxis=False)
                st.plotly_chart(fig_exp, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("Chưa có dữ liệu kinh nghiệm.")

        with chart_columns[2], st.container(border=True, key="chart_levels"):
            render_section_header("Phân bố cấp bậc", "Số việc làm theo cấp bậc")
            if "level" in filtered.columns and not filtered["level"].dropna().empty:
                level_df = filtered["level"].fillna("Chưa có dữ liệu").value_counts().reset_index()
                level_df.columns = ["level", "jobs"]
                level_df = level_df.sort_values("jobs", ascending=True)

                fig_level = px.bar(
                    level_df,
                    x="jobs",
                    y="level",
                    orientation="h",
                    labels={"jobs": "Số việc làm", "company": "Công ty", "skill": "Kỹ năng", "level": "Cấp bậc"},
                    text="jobs",
                    color="jobs",
                    color_continuous_scale=["#0891B2", "#1E40AF"],
                )
                apply_chart_style(fig_level, height=350)
                fig_level.update_layout(coloraxis_showscale=False)
                fig_level.update_traces(textposition="outside", cliponaxis=False)
                st.plotly_chart(fig_level, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("Chưa có dữ liệu cấp bậc.")

    with st.container(border=True, key="chart_salary"):
        render_section_header("Mức độ công khai lương", "Số tin có và chưa có thông tin mức lương trong bộ lọc hiện tại")
        fig_salary = go.Figure(go.Pie(
            values=[salary_jobs_count, total_jobs - salary_jobs_count],
            labels=["Công khai mức lương", "Chưa công khai"], hole=0.68,
            marker=dict(colors=[PALETTE[0], "#64748B"], line=dict(color="#FFFFFF", width=3)),
            sort=False, textinfo="percent", textposition="inside",
            hovertemplate="%{label}<br>%{value} việc làm<br>Tỷ lệ: %{percent}<extra></extra>"))
        apply_chart_style(fig_salary, height=300)
        salary_share = salary_jobs_count / total_jobs if total_jobs else 0
        fig_salary.update_layout(
            showlegend=True,
            legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),
            margin=dict(l=8, r=8, t=8, b=48),
            annotations=[dict(x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
                text=f"<b>{salary_share:.1%}</b><br>Công khai lương",
                font=dict(size=18, color="#1F2937"))])
        st.caption(f"Công khai mức lương: {salary_jobs_count:,} việc làm · "
                   f"Chưa công khai: {total_jobs - salary_jobs_count:,} việc làm")
        st.plotly_chart(fig_salary, use_container_width=True, config={"displayModeBar": False})
    st.caption("Phạm vi dữ liệu: tin tuyển dụng từ ITviec, không đại diện toàn bộ thị trường CNTT Việt Nam.")
    with st.container(border=True, key="job_table"):
        render_section_header("Việc làm mới nhất", "Việc làm đang hoạt động")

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
        st.caption("Bấm “Xem chi tiết” ở dòng việc làm để xem thông tin, lưu hoặc ứng tuyển.")

        st.dataframe(
            data_table.style.map(lambda value: "color: #1D4ED8; font-weight: 600;", subset=["_details"]),
            use_container_width=True,
            hide_index=True,
            height=450,
            key=table_key,
            on_select=partial(open_table_job, table_key, job_ids),
            selection_mode="single-cell",
            column_config={
                "job_id": None,
                "posted_date": st.column_config.DateColumn("Ngày đăng", format="DD/MM/YYYY", width="small"),
                "title": st.column_config.TextColumn("Vị trí tuyển dụng", width="large"),
                "company": st.column_config.TextColumn("Công ty", width="medium"),
                "location": st.column_config.TextColumn("Địa điểm", width="small"),
                "salary_text": st.column_config.TextColumn("Mức lương", width="medium"),
                "experience": st.column_config.TextColumn("Kinh nghiệm", width="small"),
                "level": st.column_config.TextColumn("Cấp bậc", width="small"),
                "_details": st.column_config.TextColumn("Xem chi tiết", width="small"),
            },
        )


    render_job_details(jobs)

    st.markdown('<div class="bi-footer">Vietnam IT Job Market Analytics · Phân tích dữ liệu tuyển dụng CNTT Việt Nam</div>', unsafe_allow_html=True)


if __name__ == "__main__":
    render_page()
