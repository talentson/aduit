from datetime import datetime, timedelta
from pathlib import Path
import json
import tempfile
from app.engine.quality.checkers.timeliness_checker import TimelinessChecker


class TestTimelinessChecker:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w")
        json.dump([{"title": "已废止法规示例", "replacement": "新法规2024版"}], self.tmp)
        self.tmp.close()
        self.checker = TimelinessChecker(abolished_path=Path(self.tmp.name))

    def teardown_method(self):
        Path(self.tmp.name).unlink(missing_ok=True)

    def test_abolished_regulation_detected(self):
        issues = self.checker.check_single({
            "id": "1", "title": "已废止法规示例", "content": "test",
            "category": "法规条文", "updated_at": "2026-01-01 00:00:00",
        })
        assert any("已废止" in i.description for i in issues)

    def test_active_regulation_no_issue(self):
        issues = self.checker.check_single({
            "id": "1", "title": "有效法规", "content": "test",
            "category": "法规条文", "updated_at": "2026-05-01 00:00:00",
        })
        assert len(issues) == 0

    def test_stale_content(self):
        stale_date = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d %H:%M:%S")
        issues = self.checker.check_single({
            "id": "1", "title": "旧法规", "content": "test",
            "category": "法规条文", "updated_at": stale_date,
        })
        assert any("未更新" in i.description for i in issues)

    def test_version_mismatch(self):
        old_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        new_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "test",
            "category": "法规条文", "version": 1,
            "created_at": old_date, "updated_at": new_date,
        })
        assert any("version" in i.field and "未记录" in i.description for i in issues)