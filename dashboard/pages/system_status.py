import os
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from auth import require_role
from ui_labels import display_frame
from system_status_data import load_summary, object_info, clear_status
from render_context import profiled


AWS_REGION = "ap-southeast-1"

PARQUET_KEY = (
    "analytics/itviec/current_jobs.parquet"
)

CLEAN_KEY = (
    "clean/itviec/current_jobs_clean.json"
)

VIETNAM_TZ = ZoneInfo(
    "Asia/Ho_Chi_Minh"
)

os.environ.setdefault(
    "AWS_REGION",
    AWS_REGION,
)

os.environ.setdefault(
    "AWS_DEFAULT_REGION",
    AWS_REGION,
)




def check_s3_object(key):
    return object_info(key)


def format_s3_time(dt):
    if dt is None:
        return "Chưa có dữ liệu"

    return (
        dt
        .astimezone(
            VIETNAM_TZ
        )
        .strftime(
            "%d/%m/%Y %H:%M:%S"
        )
    )


def format_athena_time(value):
    if not value:
        return "Chưa có dữ liệu"

    dt = pd.to_datetime(
        value,
        utc=True,
        errors="coerce",
    )

    if pd.isna(dt):
        return "Chưa có dữ liệu"

    return (
        dt
        .tz_convert(
            "Asia/Ho_Chi_Minh"
        )
        .strftime(
            "%d/%m/%Y %H:%M:%S"
        )
    )


@profiled("page.system_status")
def render_page():
    require_role("ADMIN")
    st.title(
        "🖥️ Trạng thái hệ thống"
    )

    st.caption(
        "Giám sát trạng thái quy trình xử lý dữ liệu và các dịch vụ AWS"
    )

    st.divider()


    try:
        with st.spinner(
            "Đang kiểm tra AWS..."
        ):
            summary = load_summary()

            parquet_info = (
                check_s3_object(
                    PARQUET_KEY
                )
            )

            clean_info = (
                check_s3_object(
                    CLEAN_KEY
                )
            )


        total_jobs = int(
            summary.iloc[0][
                "total_jobs"
            ]
            or 0
        )

        total_companies = int(
            summary.iloc[0][
                "total_companies"
            ]
            or 0
        )

        salary_jobs = int(
            summary.iloc[0][
                "salary_jobs"
            ]
            or 0
        )

        last_seen = (
            summary.iloc[0][
                "last_seen"
            ]
        )

        last_seen_vn = (
            format_athena_time(
                last_seen
            )
        )


    except Exception as error:
        st.error(
            "Không thể kết nối tới AWS."
        )

        st.caption("Kiểm tra kết nối AWS hoặc liên hệ quản trị viên.")

        st.stop()


    st.subheader(
        "📊 Tổng quan hệ thống"
    )

    c1, c2, c3, c4 = (
        st.columns(4)
    )


    with c1:
        st.metric(
            label="💼 Việc làm đang hoạt động",
            value=f"{total_jobs:,}",
        )

        st.success(
            "Athena đang kết nối"
        )


    with c2:
        st.metric(
            label="🏢 Doanh nghiệp",
            value=f"{total_companies:,}",
        )

        st.success(
            "Có dữ liệu"
        )


    with c3:
        st.metric(
            label="💰 Việc làm công khai lương",
            value=f"{salary_jobs:,}",
        )

        st.success(
            "Dữ liệu đã làm sạch"
        )


    with c4:
        st.metric(
            label="☁️ Tệp phân tích",
            value=(
                "Có dữ liệu"
                if parquet_info[
                    "exists"
                ]
                else "Lỗi"
            ),
        )

        if parquet_info[
            "exists"
        ]:
            st.success(
                "S3 đang kết nối"
            )
        else:
            st.error(
                "Lỗi kết nối S3"
            )


    st.divider()


    st.subheader(
        "☁️ Lưu trữ AWS"
    )


    left, right = (
        st.columns(2)
    )


    with left:
        st.markdown(
            "### Parquet phân tích"
        )

        if parquet_info[
            "exists"
        ]:
            st.success(
                "Tệp đang tồn tại trên Amazon S3"
            )

            size_kb = (
                parquet_info[
                    "size"
                ]
                / 1024
            )

            modified = (
                format_s3_time(
                    parquet_info[
                        "modified"
                    ]
                )
            )

            st.write(
                "**Đường dẫn đối tượng S3:**"
            )

            st.code(
                PARQUET_KEY
            )

            st.metric(
                "Dung lượng",
                f"{size_kb:.2f} KB",
            )

            st.write(
                f"**Cập nhật theo giờ Việt Nam:** {modified}"
            )

        else:
            st.error(
                "Không tìm thấy tệp Parquet"
            )


    with right:
        st.markdown(
            "### JSON đã làm sạch"
        )

        if clean_info[
            "exists"
        ]:
            st.success(
                "Tệp đang tồn tại trên Amazon S3"
            )

            size_kb = (
                clean_info[
                    "size"
                ]
                / 1024
            )

            modified = (
                format_s3_time(
                    clean_info[
                        "modified"
                    ]
                )
            )

            st.write(
                "**Đường dẫn đối tượng S3:**"
            )

            st.code(
                CLEAN_KEY
            )

            st.metric(
                "Dung lượng",
                f"{size_kb:.2f} KB",
            )

            st.write(
                f"**Cập nhật theo giờ Việt Nam:** {modified}"
            )

        else:
            st.warning(
                "Không tìm thấy JSON đã làm sạch"
            )


    st.divider()


    st.subheader(
        "🔗 Quy trình xử lý dữ liệu"
    )


    pipeline_data = pd.DataFrame(
        {
            "Thứ tự": [
                1,
                2,
                3,
                4,
                5,
                6,
            ],

            "Giai đoạn": [
                "Nguồn dữ liệu",
                "Xử lý",
                "Lưu trữ",
                "Danh mục dữ liệu",
                "Truy vấn dữ liệu",
                "Tổng quan thị trường",
            ],

            "Công nghệ": [
                "ITviec",
                "Python",
                "Amazon S3",
                "AWS Glue",
                "Amazon Athena",
                "Streamlit",
            ],

            "Trạng thái": [
                "READY",

                "READY",

                (
                    "ONLINE"
                    if parquet_info[
                        "exists"
                    ]
                    else "ERROR"
                ),

                "CONFIGURED",

                "ONLINE",

                "RUNNING",
            ],
        }
    )


    st.dataframe(
        display_frame(pipeline_data),
        use_container_width=True,
        hide_index=True,
    )


    st.divider()


    st.subheader(
        "🕒 Thông tin cập nhật"
    )


    u1, u2 = (
        st.columns(2)
    )


    with u1:
        st.metric(
            "Ghi nhận gần nhất từ Athena",
            last_seen_vn,
        )


    with u2:
        parquet_modified_vn = (
            format_s3_time(
                parquet_info[
                    "modified"
                ]
            )
            if parquet_info[
                "modified"
            ]
            else "Chưa có dữ liệu"
        )

        st.metric(
            "Parquet cập nhật trên S3",
            parquet_modified_vn,
        )


    st.caption(
        "Múi giờ hiển thị: Asia/Ho_Chi_Minh (UTC+7)"
    )


    st.divider()


    st.subheader(
        "🩺 Kiểm tra tình trạng dịch vụ"
    )


    health_data = pd.DataFrame(
        {
            "Dịch vụ": [
                "Amazon S3",
                "AWS Glue",
                "Amazon Athena",
                "Streamlit",
            ],

            "Mục đích": [
                "Lưu trữ dữ liệu",
                "Quản lý cấu trúc dữ liệu",
                "Truy vấn dữ liệu",
                "Tổng quan thị trường",
            ],

            "Trạng thái": [
                (
                    "ONLINE"
                    if parquet_info[
                        "exists"
                    ]
                    else "ERROR"
                ),

                "CONFIGURED",

                "ONLINE",

                "RUNNING",
            ],
        }
    )


    st.dataframe(
        display_frame(health_data),
        use_container_width=True,
        hide_index=True,
    )


    st.divider()


    if st.button(
        "🔄 Kiểm tra lại hệ thống",
        type="primary",
        use_container_width=True,
    ):
        clear_status()
        st.rerun()



if __name__ == "__main__":
    render_page()
