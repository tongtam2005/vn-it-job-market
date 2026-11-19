import sys
from pathlib import Path
import unittest
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from ui_labels import display_frame, message_vi, label, ROLE_LABELS


class VietnamesePresentationTests(unittest.TestCase):
    def test_display_copy_preserves_backend_fields_values_and_source_text(self):
        source = pd.DataFrame([dict(job_id="itviec_123", title="Senior Java Developer", company="Example Company",
            status="DELETED", reason="Wrong parsing", action="DELETE_JOB", old_status="ACTIVE")])
        before = source.copy(deep=True)
        shown = display_frame(source)
        pd.testing.assert_frame_equal(source, before)
        self.assertEqual(shown.iloc[0]["Trạng thái"], "Đã xóa")
        self.assertEqual(shown.iloc[0]["Lý do"], "Lỗi thu thập dữ liệu")
        self.assertEqual(shown.iloc[0]["Thao tác"], "Xóa việc làm")
        self.assertEqual(shown.iloc[0]["Vị trí tuyển dụng"], "Senior Java Developer")
        self.assertEqual(shown.iloc[0]["Công ty"], "Example Company")
        self.assertEqual(shown.iloc[0]["Mã việc làm"], "itviec_123")

    def test_unknown_labels_fall_back_without_corrupting_ids(self):
        self.assertEqual(label("FUTURE_VALUE", ROLE_LABELS), "FUTURE_VALUE")
        self.assertEqual(label(None, ROLE_LABELS), None)
        shown = message_vi("Chỉ ADMIN quản lý job; job_id và job_moderation.json giữ nguyên.")
        self.assertIn("Quản trị viên", shown)
        self.assertIn("việc làm", shown)
        self.assertIn("job_id", shown)
        self.assertIn("job_moderation.json", shown)

    def test_level_values_remain_original_while_headers_are_vietnamese(self):
        levels = ["Intern", "Fresher", "Junior", "Middle", "Senior", "Lead", "Principal",
                  "Architect", "Expert", "Manager", "Head", "Director", "Executive",
                  "All levels", "Không xác định", "Future level", None]
        source = pd.DataFrame({"level": levels, "level_raw": levels, "status": ["ACTIVE"] * len(levels)})
        before = source.copy(deep=True)
        shown = display_frame(source)
        pd.testing.assert_series_equal(shown["Cấp bậc"], source["level"].rename("Cấp bậc"))
        pd.testing.assert_series_equal(shown["level_raw"], source["level_raw"])
        self.assertEqual(set(shown["Trạng thái"]), {"Đang hoạt động"})
        pd.testing.assert_frame_equal(source, before)


if __name__ == "__main__":
    unittest.main()
