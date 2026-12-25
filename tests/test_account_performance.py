import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.account_performance import (
    analyze_account_performance_trend,
    analyze_content_performance_cohorts,
    compare_account_performance,
    get_account_performance,
    list_account_performance,
    record_account_performance,
)
from engine.workspace_accounts import create_workspace_account, link_account_to_project
from engine.content import create_content
from engine.bridge import dispatch
from engine.agent_context import build_agent_context
from engine.projects import create_project
from engine.workspace_accounts import link_account_to_project
from engine.workspaces import WorkspaceError, create_workspace


class AccountPerformanceSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(Path(self.temp.name) / "workspaces")
        })
        self.env.start()
        self.workspace = create_workspace("Performance")
        self.account = create_workspace_account(
            self.workspace["id"], "YouTube", "Main Channel", handle="@main"
        )

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def record(self, **changes):
        values = {
            "period_start": "2026-12-01",
            "period_end": "2026-12-07",
            "metrics": {"views": 1200, "likes": 84, "watch_time_seconds": 3600.5},
        }
        values.update(changes)
        return record_account_performance(
            self.workspace["id"], self.account["id"], **values
        )

    def test_snapshot_preserves_raw_metrics_and_provenance(self):
        item = self.record(source="platform_export", source_ref="export-2026-12-07")
        self.assertEqual(item["account_id"], self.account["id"])
        self.assertEqual(item["account_platform"], "YouTube")
        self.assertEqual(item["account_label"], "@main")
        self.assertEqual(item["metrics"]["views"], 1200)
        self.assertEqual(item["metrics"]["watch_time_seconds"], 3600.5)
        self.assertEqual(item["source"], "platform_export")
        self.assertEqual(item["source_ref"], "export-2026-12-07")
        self.assertEqual(get_account_performance(self.workspace["id"], item["id"]), item)

    def test_list_filters_by_account_and_sorts_newest_period_first(self):
        older = self.record(period_start="2026-11-01", period_end="2026-11-07")
        newer = self.record(period_start="2026-12-01", period_end="2026-12-07")
        other = create_workspace_account(self.workspace["id"], "TikTok", "Shorts")
        record_account_performance(
            self.workspace["id"], other["id"], period_start="2026-12-01",
            period_end="2026-12-07", metrics={"views": 20},
        )
        all_items = list_account_performance(self.workspace["id"], account_id=self.account["id"])
        self.assertEqual([item["id"] for item in all_items[:2]], [newer["id"], older["id"]])
        self.assertEqual(len(list_account_performance(
            self.workspace["id"], account_id=self.account["id"]
        )), 2)

    def test_content_variant_attribution_requires_a_linked_account_and_full_scope(self):
        project = create_project(self.workspace["id"], "Variant performance")
        content = create_content(
            self.workspace["id"], project["id"], "Short A", content_type="video"
        )
        with self.assertRaises(WorkspaceError):
            self.record(
                project_id=project["id"], content_id=content["id"],
                content_variant="9:16",
            )
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        item = self.record(
            project_id=project["id"], content_id=content["id"],
            content_variant="YouTube Shorts · 9:16",
        )
        self.assertEqual(item["project_id"], project["id"])
        self.assertEqual(item["content_id"], content["id"])
        self.assertEqual(item["content_variant"], "YouTube Shorts · 9:16")
        with self.assertRaises(WorkspaceError):
            self.record(project_id=project["id"], content_id=content["id"])

    def test_date_time_periods_require_timezone_and_order(self):
        item = self.record(
            period_start="2026-12-01T00:00:00+07:00",
            period_end="2026-12-02T00:00:00+07:00",
        )
        self.assertTrue(item["period_start"].endswith("+00:00"))
        with self.assertRaises(WorkspaceError):
            self.record(
                period_start="2026-12-01T00:00:00",
                period_end="2026-12-02T00:00:00+00:00",
            )
        with self.assertRaises(WorkspaceError):
            self.record(period_start="2026-12-07", period_end="2026-12-01")

    def test_compare_same_account_equal_periods_and_derived_engagement_rate(self):
        previous = self.record(
            period_start="2026-11-01", period_end="2026-11-08",
            metrics={"views": 1000, "reach": 800, "likes": 40, "comments": 8, "shares": 4, "saves": 8},
        )
        current = self.record(
            period_start="2026-11-08", period_end="2026-11-15",
            metrics={"views": 1500, "reach": 1000, "likes": 60, "comments": 10, "shares": 5, "saves": 15},
        )
        result = compare_account_performance(
            self.workspace["id"], current["id"], previous["id"]
        )
        self.assertTrue(result["period_lengths_equal"])
        self.assertEqual(result["metrics"]["views"]["delta"], 500)
        self.assertEqual(result["metrics"]["views"]["change_percent"], 50.0)
        self.assertAlmostEqual(
            result["derived_metrics"]["engagement_rate_by_reach_percent"]["previous"], 7.5
        )
        self.assertAlmostEqual(
            result["derived_metrics"]["engagement_rate_by_reach_percent"]["current"], 9.0
        )
        self.assertIn("Perubahan metrik tidak membuktikan hubungan sebab-akibat.", result["limitations"])

    def test_compare_unequal_periods_withholds_percentage_and_derived_rate(self):
        previous = self.record(
            period_start="2026-11-01", period_end="2026-11-08",
            metrics={"views": 1000, "reach": 800, "likes": 40, "comments": 8, "shares": 4, "saves": 8},
        )
        current = self.record(
            period_start="2026-11-08", period_end="2026-11-22",
            metrics={"views": 1500, "reach": 1000, "likes": 60, "comments": 10, "shares": 5, "saves": 15},
        )
        result = compare_account_performance(
            self.workspace["id"], current["id"], previous["id"]
        )
        self.assertFalse(result["period_lengths_equal"])
        self.assertEqual(result["metrics"]["views"]["delta"], 500)
        self.assertIsNone(result["metrics"]["views"]["change_percent"])
        self.assertEqual(result["metrics"]["views"]["status"], "unequal_period_length")
        self.assertEqual(result["derived_metrics"], {})

    def test_compare_rejects_different_accounts_overlapping_periods_and_zero_baseline(self):
        previous = self.record(
            period_start="2026-11-01", period_end="2026-11-08",
            metrics={"views": 0},
        )
        zero_baseline_current = self.record(
            period_start="2026-11-08", period_end="2026-11-15",
            metrics={"views": 20},
        )
        result = compare_account_performance(
            self.workspace["id"], zero_baseline_current["id"], previous["id"]
        )
        self.assertIsNone(result["metrics"]["views"]["change_percent"])
        self.assertEqual(result["metrics"]["views"]["status"], "zero_baseline")
        other = create_workspace_account(self.workspace["id"], "TikTok", "Other")
        different = record_account_performance(
            self.workspace["id"], other["id"], period_start="2026-11-08",
            period_end="2026-11-15", metrics={"views": 50},
        )
        with self.assertRaises(WorkspaceError):
            compare_account_performance(
                self.workspace["id"], different["id"], previous["id"]
            )
        overlapping = self.record(
            period_start="2026-11-07", period_end="2026-11-14", metrics={"views": 30}
        )
        with self.assertRaises(WorkspaceError):
            compare_account_performance(
                self.workspace["id"], overlapping["id"], previous["id"]
            )

    def test_bridge_exposes_performance_comparison(self):
        previous = self.record(
            period_start="2026-11-01", period_end="2026-11-08", metrics={"views": 100}
        )
        current = self.record(
            period_start="2026-11-08", period_end="2026-11-15", metrics={"views": 125}
        )
        result = dispatch("workspace_account.performance.compare", {
            "workspace_id": self.workspace["id"],
            "current_snapshot_id": current["id"],
            "previous_snapshot_id": previous["id"],
        })
        self.assertEqual(result["metrics"]["views"]["change_percent"], 25.0)

    def test_trend_requires_three_comparable_periods_and_reports_direction(self):
        self.record(
            period_start="2026-10-01", period_end="2026-10-08",
            metrics={"views": 100, "likes": 5},
        )
        self.record(
            period_start="2026-10-08", period_end="2026-10-15",
            metrics={"views": 150, "likes": 7},
        )
        self.record(
            period_start="2026-10-15", period_end="2026-10-22",
            metrics={"views": 220, "likes": 9},
        )
        result = analyze_account_performance_trend(
            self.workspace["id"], self.account["id"]
        )
        self.assertEqual(result["observation_count"], 3)
        self.assertEqual(result["metrics"]["views"]["direction"], "up")
        self.assertEqual(result["metrics"]["views"]["delta"], 120)
        self.assertAlmostEqual(result["metrics"]["views"]["change_percent"], 120.0)
        self.assertEqual(result["metrics"]["likes"]["direction"], "up")

    def test_trend_withholds_direction_for_incomplete_or_unequal_series(self):
        self.record(
            period_start="2026-10-01", period_end="2026-10-08",
            metrics={"views": 100, "likes": 5},
        )
        self.record(
            period_start="2026-10-08", period_end="2026-10-15",
            metrics={"views": 150},
        )
        self.record(
            period_start="2026-10-15", period_end="2026-10-29",
            metrics={"views": 220, "likes": 9},
        )
        result = analyze_account_performance_trend(
            self.workspace["id"], self.account["id"]
        )
        self.assertEqual(result["metrics"]["views"]["status"], "unequal_period_length")
        self.assertIsNone(result["metrics"]["views"]["direction"])
        self.assertEqual(result["metrics"]["likes"]["status"], "incomplete_coverage")
        with self.assertRaises(WorkspaceError):
            analyze_account_performance_trend(
                self.workspace["id"], self.account["id"], limit=2
            )

    def test_bridge_exposes_multi_period_trend(self):
        for index, value in enumerate((100, 125, 160)):
            start_day = 1 + index * 7
            end_day = start_day + 7
            self.record(
                period_start=f"2026-10-{start_day:02d}",
                period_end=f"2026-10-{end_day:02d}",
                metrics={"views": value},
            )
        result = dispatch("workspace_account.performance.trend", {
            "workspace_id": self.workspace["id"], "account_id": self.account["id"]
        })
        self.assertEqual(result["metrics"]["views"]["direction"], "up")

    def test_rejects_unknown_or_empty_metrics(self):
        with self.assertRaises(WorkspaceError):
            self.record(metrics={})
        with self.assertRaises(WorkspaceError):
            self.record(metrics={"engagement_magic": 99})

    def test_rejects_negative_nonfinite_boolean_and_fractional_counts(self):
        for value in (-1, 10**1000, float("nan"), float("inf"), True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(WorkspaceError):
                    self.record(metrics={"views": value})

    def test_average_viewed_percentage_uses_positive_video_duration_denominator(self):
        project = create_project(self.workspace["id"], "Retention comparison")
        content = create_content(self.workspace["id"], project["id"], "Video", content_type="video")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        attribution = {
            "project_id": project["id"], "content_id": content["id"],
            "content_variant": "Video 16:9",
        }
        previous = self.record(
            period_start="2026-11-01", period_end="2026-11-08",
            metrics={"avg_view_duration_seconds": 30, "video_duration_seconds": 60},
            **attribution,
        )
        current = self.record(
            period_start="2026-11-08", period_end="2026-11-15",
            metrics={"avg_view_duration_seconds": 45, "video_duration_seconds": 60},
            **attribution,
        )
        result = compare_account_performance(
            self.workspace["id"], current["id"], previous["id"]
        )
        retention = result["derived_metrics"]["average_viewed_percentage"]
        self.assertEqual(retention["previous"], 50.0)
        self.assertEqual(retention["current"], 75.0)
        self.assertEqual(retention["delta_percentage_points"], 25.0)
        with self.assertRaisesRegex(WorkspaceError, "lebih besar dari nol"):
            self.record(metrics={"avg_view_duration_seconds": 30, "video_duration_seconds": 0})
        with self.assertRaisesRegex(WorkspaceError, "snapshot Content"):
            self.record(metrics={"avg_view_duration_seconds": 30, "video_duration_seconds": 60})

    def test_retention_trend_requires_complete_duration_and_average_view_coverage(self):
        project = create_project(self.workspace["id"], "Retention trend")
        content = create_content(self.workspace["id"], project["id"], "One video", content_type="video")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        attribution = {
            "project_id": project["id"], "content_id": content["id"],
            "content_variant": "One video",
        }
        for index, average in enumerate((20, 30, 40)):
            self.record(
                period_start=f"2026-10-{1 + index * 7:02d}",
                period_end=f"2026-10-{8 + index * 7:02d}",
                metrics={"avg_view_duration_seconds": average, "video_duration_seconds": 80},
                **attribution,
            )
        result = analyze_account_performance_trend(
            self.workspace["id"], self.account["id"]
        )
        retention = result["metrics"]["average_viewed_percentage"]
        self.assertEqual([item["value"] for item in retention["observations"]], [25.0, 37.5, 50.0])
        self.assertEqual(retention["direction"], "up")
        self.assertEqual(retention["delta"], 25.0)

    def test_retention_trend_withholds_direction_for_mixed_content_ids(self):
        project = create_project(self.workspace["id"], "Mixed retention trend")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        for index, average in enumerate((20, 30, 40)):
            content = create_content(
                self.workspace["id"], project["id"], f"Video {index}", content_type="video"
            )
            self.record(
                period_start=f"2026-10-{1 + index * 7:02d}",
                period_end=f"2026-10-{8 + index * 7:02d}",
                metrics={"avg_view_duration_seconds": average, "video_duration_seconds": 80},
                project_id=project["id"], content_id=content["id"],
                content_variant=f"Video {index}",
            )
        result = analyze_account_performance_trend(
            self.workspace["id"], self.account["id"]
        )
        retention = result["metrics"]["average_viewed_percentage"]
        self.assertEqual(retention["status"], "mixed_content_scope")
        self.assertIsNone(retention["direction"])

    def test_retention_cohort_ranking_uses_per_content_duration_denominator(self):
        project = create_project(self.workspace["id"], "Retention cohorts")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        for index, (variant, average, duration) in enumerate((
            ("Short", 20, 40), ("Short", 30, 60),
            ("Long", 40, 120), ("Long", 60, 120),
        )):
            content = create_content(
                self.workspace["id"], project["id"], f"Video {index}", content_type="video"
            )
            self.record(
                period_start="2026-12-01", period_end="2026-12-08",
                metrics={"avg_view_duration_seconds": average, "video_duration_seconds": duration},
                project_id=project["id"], content_id=content["id"], content_variant=variant,
            )
        result = analyze_content_performance_cohorts(
            self.workspace["id"], self.account["id"], metric="average_viewed_percentage"
        )
        self.assertTrue(result["comparable"])
        self.assertEqual(result["cohorts"]["Short"]["mean"], 50.0)
        self.assertEqual(result["cohorts"]["Long"]["mean"], 41.666666666666664)
        self.assertEqual(result["ranking_by_mean"][0]["variant"], "Short")

    def test_duration_metrics_accept_finite_nonnegative_numbers(self):
        item = self.record(metrics={"avg_view_duration_seconds": 12.75})
        self.assertEqual(item["metrics"]["avg_view_duration_seconds"], 12.75)

    def test_rejects_unsupported_sources_and_oversized_fields(self):
        with self.assertRaises(WorkspaceError):
            self.record(source="api")
        with self.assertRaises(WorkspaceError):
            self.record(source=[])
        with self.assertRaises(WorkspaceError):
            self.record(source_ref="x" * 2049)
        with self.assertRaises(WorkspaceError):
            self.record(notes="x" * 2001)


    def test_bridge_records_and_lists_account_performance(self):
        payload = {
            "workspace_id": self.workspace["id"],
            "account_id": self.account["id"],
            "period_start": "2026-12-01",
            "period_end": "2026-12-07",
            "metrics": {"views": 4500, "shares": 42},
            "source": "manual",
            "notes": "Angka dimasukkan dari dashboard platform.",
        }
        created = dispatch("workspace_account.performance.record", payload)
        listed = dispatch("workspace_account.performance.list", {
            "workspace_id": self.workspace["id"], "account_id": self.account["id"]
        })
        fetched = dispatch("workspace_account.performance.get", {
            "workspace_id": self.workspace["id"], "id": created["id"]
        })
        self.assertEqual(listed["snapshots"][0]["id"], created["id"])
        self.assertEqual(fetched["metrics"], {"views": 4500, "shares": 42})

    def test_relevant_agent_context_receives_only_linked_account_performance(self):
        project = create_project(self.workspace["id"], "Performance review")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        self.record(period_start="2026-12-01", period_end="2026-12-08", metrics={"views": 9000, "likes": 510})
        self.record(
            period_start="2026-12-08", period_end="2026-12-15",
            metrics={"views": 10800, "likes": 620},
        )
        self.record(
            period_start="2026-12-16", period_end="2026-12-23",
            metrics={"views": 12960, "likes": 730},
        )
        unlinked = create_workspace_account(self.workspace["id"], "TikTok", "Unlinked")
        record_account_performance(
            self.workspace["id"], unlinked["id"], period_start="2026-12-01",
            period_end="2026-12-07", metrics={"views": 999999},
        )
        result = build_agent_context(
            self.workspace["id"], project["id"],
            current_instruction="Analisis performa akun dan metrik views",
        )
        accounts = result["context"]["social_accounts"]
        self.assertEqual(len(accounts), 1)
        self.assertEqual(accounts[0]["id"], self.account["id"])
        self.assertEqual(accounts[0]["performance_snapshots"][0]["metrics"]["views"], 12960)
        self.assertEqual(accounts[0]["performance_comparison"]["metrics"]["views"]["delta"], 2160)
        self.assertEqual(accounts[0]["performance_comparison"]["metrics"]["views"]["change_percent"], 20.0)
        self.assertEqual(accounts[0]["performance_trend"]["metrics"]["views"]["direction"], "up")
        self.assertEqual(accounts[0]["performance_trend"]["metrics"]["views"]["delta"], 3960)


    def test_content_cohorts_compare_variant_means_using_latest_snapshot_per_content(self):
        project = create_project(self.workspace["id"], "Cohort analysis")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        content_a = create_content(self.workspace["id"], project["id"], "Short A", content_type="video")
        content_b = create_content(self.workspace["id"], project["id"], "Short B", content_type="video")
        content_c = create_content(self.workspace["id"], project["id"], "Long A", content_type="video")
        content_d = create_content(self.workspace["id"], project["id"], "Long B", content_type="video")
        for content, variant, views in (
            (content_a, "Short 9:16", 1000), (content_b, "Short 9:16", 1600),
            (content_c, "Long 16:9", 5000), (content_d, "Long 16:9", 7000),
        ):
            self.record(
                period_start="2026-12-01", period_end="2026-12-08",
                metrics={"views": views}, project_id=project["id"],
                content_id=content["id"], content_variant=variant,
            )
        # A later correction snapshot for the same content replaces, rather than duplicates, its earlier value.
        self.record(
            period_start="2026-12-08", period_end="2026-12-15",
            metrics={"views": 1800}, project_id=project["id"],
            content_id=content_b["id"], content_variant="Short 9:16",
        )
        result = analyze_content_performance_cohorts(self.workspace["id"], self.account["id"])
        self.assertTrue(result["comparable"])
        self.assertEqual(result["content_count"], 4)
        self.assertEqual(result["cohorts"]["Short 9:16"]["content_count"], 2)
        self.assertEqual(result["cohorts"]["Short 9:16"]["mean"], 1400)
        self.assertEqual(result["ranking_by_mean"][0]["variant"], "Long 16:9")

    def test_content_cohort_ranking_is_withheld_for_unequal_periods_or_missing_metric(self):
        project = create_project(self.workspace["id"], "Cohort limits")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        items = [
            create_content(self.workspace["id"], project["id"], f"Clip {i}", content_type="video")
            for i in range(4)
        ]
        for index, content in enumerate(items):
            self.record(
                period_start="2026-12-01",
                period_end="2026-12-08" if index != 3 else "2026-12-15",
                metrics={"views": 100 + index},
                project_id=project["id"], content_id=content["id"],
                content_variant="Short 9:16" if index < 2 else "Long 16:9",
            )
        result = analyze_content_performance_cohorts(self.workspace["id"], self.account["id"])
        self.assertFalse(result["comparable"])
        self.assertEqual(result["ranking_by_mean"], [])
        self.assertEqual(result["status"], "unequal_period_length")

    def test_bridge_exposes_content_performance_cohorts(self):
        project = create_project(self.workspace["id"], "Bridge cohort")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        for index, views in enumerate((100, 200, 300, 400)):
            content = create_content(
                self.workspace["id"], project["id"], f"Video {index}", content_type="video"
            )
            self.record(
                period_start="2026-12-01", period_end="2026-12-08",
                metrics={"views": views}, project_id=project["id"],
                content_id=content["id"],
                content_variant="Vertical" if index < 2 else "Horizontal",
            )
        result = dispatch("workspace_account.performance.cohorts", {
            "workspace_id": self.workspace["id"], "account_id": self.account["id"],
            "metric": "views",
        })
        self.assertTrue(result["comparable"])
        self.assertEqual(result["ranking_by_mean"][0]["variant"], "Horizontal")

    def test_relevant_agent_context_receives_content_variant_cohorts(self):
        project = create_project(self.workspace["id"], "Content cohort context")
        link_account_to_project(self.workspace["id"], project["id"], self.account["id"])
        for index, (variant, views) in enumerate((
            ("Vertical", 100), ("Vertical", 300),
            ("Horizontal", 800), ("Horizontal", 1000),
        )):
            content = create_content(
                self.workspace["id"], project["id"], f"Video {index}", content_type="video"
            )
            self.record(
                period_start="2026-12-01", period_end="2026-12-08",
                metrics={
                    "views": views,
                    "avg_view_duration_seconds": 50 if variant == "Vertical" else 70,
                    "video_duration_seconds": 100,
                }, project_id=project["id"],
                content_id=content["id"], content_variant=variant,
            )
        result = build_agent_context(
            self.workspace["id"], project["id"],
            current_instruction="Analisis performa konten dan bandingkan format",
        )
        account = result["context"]["social_accounts"][0]
        self.assertTrue(account["performance_cohorts"]["comparable"])
        self.assertEqual(account["performance_cohorts"]["ranking_by_mean"][0]["variant"], "Horizontal")
        self.assertTrue(account["performance_retention_cohorts"]["comparable"])
        self.assertEqual(account["performance_retention_cohorts"]["ranking_by_mean"][0]["variant"], "Horizontal")
        self.assertEqual(account["performance_retention_cohorts"]["ranking_by_mean"][0]["mean"], 70.0)

    def test_limit_is_bounded(self):
        with self.assertRaises(WorkspaceError):
            list_account_performance(self.workspace["id"], limit=0)
        with self.assertRaises(WorkspaceError):
            list_account_performance(self.workspace["id"], limit=True)


if __name__ == "__main__":
    unittest.main()
