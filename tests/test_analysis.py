import json
import sqlite3
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from osslab.analyze import analyze_source, classify_subject, community_stats, statistics
from osslab.collect import GitHubClient, parse_git_log
from osslab.common import ROOT, read_json, write_json
from osslab.contracts import checked_chunked, chunk_count, wrong_chunk_count
from osslab.experiments import CountingIterator, load_target, reference_windowed, symbolic_status
from osslab.report import table
from osslab.store import relational_demo, store


def workspace():
    # 保留独立测试产物，不批量删除任何目录或文件。
    p = ROOT / "tests" / "_runs" / uuid.uuid4().hex
    p.mkdir(parents=True)
    return p


class GitParsingTests(unittest.TestCase):
    def test_unicode_author_and_subject(self):
        text = "\x1eabc\x1f张三\x1fA@EXAMPLE.COM\x1f2024-01-01T01:00:00+08:00\x1f2024-01-01T00:00:00Z\x1fp1 p2\x1f修复 空输入\n"
        row = parse_git_log(text)[0]
        self.assertEqual(row["author"], "张三")
        self.assertEqual(row["author_email"], "a@example.com")
        self.assertEqual(row["parents"], ["p1", "p2"])
        self.assertEqual(row["subject"], "修复 空输入")

    def test_multiple_records_and_root(self):
        record = "\x1eabc\x1fA\x1fa@x\x1f2020-01-01\x1f2020-01-01\x1f\x1finit\n"
        rows = parse_git_log(record + record.replace("abc", "def"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["parents"], [])

    def test_malformed_log_is_not_silently_dropped(self):
        with self.assertRaises(ValueError):
            parse_git_log("\x1ebroken")

    def test_empty_log(self):
        self.assertEqual(parse_git_log("\n"), [])

    def test_classification_word_boundaries(self):
        self.assertEqual(classify_subject("prefix lookup"), "other")
        self.assertEqual(classify_subject("Fix parser; add tests"), "fix_keyword")
        self.assertEqual(classify_subject("Improve coverage"), "test_keyword")
        self.assertEqual(classify_subject("Update docs"), "docs_keyword")
        self.assertEqual(classify_subject("Add feature"), "feature_keyword")


class StaticAnalysisTests(unittest.TestCase):
    def test_nested_decisions_do_not_inflate_parent(self):
        rows = analyze_source("def outer(x):\n    def inner(y):\n        if y:\n            return 1\n    return inner(x)\n", "example.py")
        self.assertEqual([r["name"] for r in rows], ["outer", "outer.inner"])
        self.assertEqual(rows[0]["decision_estimate"], 1)
        self.assertEqual(rows[1]["decision_estimate"], 2)
        self.assertEqual(rows[0]["calls"], {"inner": 1})

    def test_method_qualified_names(self):
        rows = analyze_source('class C:\n    def m(self):\n        """doc"""\n        return 1\n', "c.py")
        self.assertEqual(rows[0]["name"], "C.m")
        self.assertTrue(rows[0]["has_docstring"])

    def test_comprehension_and_boolean_decisions(self):
        rows = analyze_source("def f(xs):\n    return [x for x in xs if x and x > 0]\n", "f.py")
        self.assertEqual(rows[0]["decision_estimate"], 4)

    def test_invalid_source_fails(self):
        with self.assertRaises(SyntaxError):
            analyze_source("def bad(:", "bad.py")


class CommunityTests(unittest.TestCase):
    def test_tool_crash_is_not_a_counterexample(self):
        self.assertEqual(symbolic_status(1, "Traceback (most recent call last):\nUnicodeDecodeError"), "tool_error")
        self.assertEqual(symbolic_status(1, "a.py:12: error: false when calling f(1)"), "counterexample")
        self.assertEqual(symbolic_status(0, "a.py:12: info: Not confirmed."), "inconclusive")

    def test_closed_median_excludes_open_items(self):
        def row(created, closed):
            return {"created_at": created, "closed_at": closed, "labels": ["bug"]}
        data = [row("2026-01-01T00:00:00Z", "2026-01-03T00:00:00Z"),
                row("2026-01-01T00:00:00Z", None)]
        r = community_stats(data, "2026-01-11T00:00:00Z")
        self.assertEqual(r["closed_median_days"], 2)
        self.assertEqual(r["open_median_age_days"], 10)
        self.assertEqual(r["labels"]["bug"], 2)

    def test_empty_community(self):
        r = community_stats([], "2026-01-01T00:00:00Z")
        self.assertEqual(r["count"], 0)
        self.assertIsNone(r["closed_median_days"])

    def test_offline_cache_never_needs_network(self):
        p = workspace()
        write_json(p / "repo.json", {"data": {"name": "cached"}})
        with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")):
            self.assertEqual(GitHubClient(p, offline=True).get("owner/repo", "repo")["data"]["name"], "cached")

    def test_offline_missing_cache_fails(self):
        with self.assertRaises(FileNotFoundError):
            GitHubClient(workspace(), offline=True).get("owner/repo", "missing")

    def test_default_mode_uses_existing_cache(self):
        p = workspace()
        write_json(p / "existing.json", {"data": [1, 2]})
        self.assertEqual(GitHubClient(p).get("unused", "existing")["data"], [1, 2])


class TargetAndContractsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target = load_target()

    def test_real_source_location(self):
        self.assertIn("upstream", self.target.__file__)

    def test_chunk_count_contract_matches_actual_group_count(self):
        for length in range(20):
            for size in range(1, 8):
                with self.subTest(length=length, size=size):
                    self.assertEqual(chunk_count(length, size), len(list(self.target.chunked(range(length), size))))

    def test_invalid_contract_input(self):
        import icontract
        for length, size in [(-1, 2), (2, 0), (2, -1)]:
            with self.assertRaises(icontract.ViolationError):
                chunk_count(length, size)

    def test_injected_fault_is_detected(self):
        import icontract
        with self.assertRaises(icontract.ViolationError):
            wrong_chunk_count(3, 2)

    def test_adapter_preserves_order_and_values(self):
        self.assertEqual(checked_chunked([3, -1, 3, 0, 9], 2), [[3, -1], [3, 0], [9]])
        self.assertEqual(checked_chunked([], 2), [])

    def test_reference_window_is_independent_and_matches_cases(self):
        for length in range(15):
            for n in range(1, 8):
                for step in range(1, 9):
                    values = list(range(length))
                    with self.subTest(length=length, n=n, step=step):
                        self.assertEqual(reference_windowed(values, n, step), list(self.target.windowed(values, n, step=step)))

    def test_reference_window_rejects_invalid_sizes(self):
        with self.assertRaises(ValueError):
            reference_windowed([1], 0)
        with self.assertRaises(ValueError):
            reference_windowed([1], 1, 0)

    def test_peek_is_non_consuming_for_result_sequence(self):
        p = self.target.peekable([4, 5])
        self.assertEqual(p.peek(), 4)
        self.assertEqual(p.peek(), 4)
        self.assertEqual(list(p), [4, 5])

    def test_counting_iterator_tracks_real_consumption(self):
        it = CountingIterator(3)
        self.assertEqual(next(it), 0)
        self.assertEqual(it.count, 1)
        self.assertEqual(list(it), [1, 2])
        self.assertEqual(it.count, 3)


class StorageAndReportTests(unittest.TestCase):
    def dataset(self):
        history = {"commits": [{"sha": "s1", "author": "A'; DROP TABLE commits;--", "author_email": "a@x",
                                "authored_at": "2026-01-01T00:00:00Z", "committed_at": "2026-01-01T00:00:00Z",
                                "parents": [], "subject": "initial"}]}
        return {"git": history, "community": {"issues": [], "pull_requests": []}}

    def test_database_rebuild_is_repeatable_and_queries_parameterized(self):
        p = workspace()
        (p / "data").mkdir()
        (p / "reports").mkdir()
        with patch("osslab.store.ROOT", p):
            path = store(self.dataset())
            store(self.dataset())
            a = relational_demo(path)
            b = relational_demo(path)
        self.assertTrue(a["sql_equivalent"])
        self.assertEqual(a["rows"], b["rows"])
        with sqlite3.connect(path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM commits").fetchone()[0], 1)

    def test_html_escapes_untrusted_source_values(self):
        value = table(["<script>"], [["<img src=x onerror=alert(1)>"]])
        self.assertNotIn("<script>", value)
        self.assertIn("&lt;img", value)

    def test_current_data_and_statistical_totals_agree(self):
        path = ROOT / "reports" / "statistics.json"
        if not path.exists():
            self.skipTest("首次采集前无集成数据")
        r = read_json(path)
        self.assertEqual(sum(r["monthly"].values()), r["commit_count"])
        self.assertEqual(sum(r["categories"].values()), r["commit_count"])
        self.assertEqual(r["issues"]["open_count"] + r["issues"]["closed_count"], r["issues"]["count"])

    def test_report_images_exist(self):
        import re
        path = ROOT / "reports" / "final_report.html"
        if not path.exists():
            self.skipTest("首次生成报告前无页面")
        images = re.findall(r'<img[^>]*src="([^"]+)"', path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(images), 10)
        self.assertTrue(all((path.parent / image).is_file() for image in images))


if __name__ == "__main__":
    unittest.main()
