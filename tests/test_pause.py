"""暂停状态：时长、到期、以及写回 config.json 时保留其它字段。"""

from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

import eye_care


class PauseStateTests(unittest.TestCase):
    def test_menu_labels_match_the_four_choices(self) -> None:
        self.assertEqual(
            [label for _kind, label in eye_care.PAUSE_MENU_LABELS],
            ["暂停 8 小时", "暂停 1 天", "暂停 3 天", "永久暂停"],
        )
        self.assertEqual(
            set(eye_care._TRAY_PAUSE_COMMANDS.values()),
            {"8h", "1d", "3d", "permanent"},
        )

    def test_durations_are_exact_hours(self) -> None:
        self.assertEqual(eye_care.PAUSE_DURATION_SECONDS["8h"], 8 * 60 * 60)
        self.assertEqual(eye_care.PAUSE_DURATION_SECONDS["1d"], 24 * 60 * 60)
        self.assertEqual(eye_care.PAUSE_DURATION_SECONDS["3d"], 3 * 24 * 60 * 60)
        self.assertNotIn("permanent", eye_care.PAUSE_DURATION_SECONDS)

    def test_timed_pause_expires_and_shows_local_resume_time(self) -> None:
        now = 1_700_000_000.2
        state = eye_care.start_pause("8h", now)
        self.assertEqual(state.kind, "8h")
        self.assertIsNotNone(state.until)
        assert state.until is not None
        self.assertGreaterEqual(state.until - now, 8 * 60 * 60)
        self.assertLess(state.until - now, 8 * 60 * 60 + 1)
        self.assertTrue(state.is_active(now))
        self.assertTrue(state.is_active(state.until - 0.001))
        self.assertFalse(state.is_active(state.until))
        stamp = datetime.fromtimestamp(state.until).strftime("%Y-%m-%d %H:%M")
        self.assertEqual(state.menu_label(now), f"已暂停，{stamp} 恢复")
        self.assertTrue(state.hud_detail(now).endswith("恢复"))

    def test_one_day_and_three_days(self) -> None:
        now = 1_700_000_000.0
        one_day = eye_care.start_pause("1d", now)
        three = eye_care.start_pause("3d", now)
        assert one_day.until is not None and three.until is not None
        self.assertEqual(one_day.until - int(now), 24 * 60 * 60)
        self.assertEqual(three.until - int(now), 3 * 24 * 60 * 60)

    def test_permanent_stays_until_cleared(self) -> None:
        state = eye_care.start_pause("permanent", time.time())
        self.assertTrue(state.is_active(time.time() + 10**9))
        self.assertEqual(state.menu_label(), "已永久暂停，需手动恢复")
        self.assertEqual(state.hud_detail(), "直到手动恢复")
        cleared, changed = eye_care.normalize_pause(state, time.time() + 10**9)
        self.assertFalse(changed)
        self.assertTrue(cleared.is_active())

    def test_expired_timed_pause_normalizes_to_clear(self) -> None:
        state = eye_care.PauseState(kind="1d", until=100)
        cleared, changed = eye_care.normalize_pause(state, 100)
        self.assertTrue(changed)
        self.assertFalse(cleared.is_active(100))
        self.assertIsNone(cleared.kind)
        same, unchanged = eye_care.normalize_pause(eye_care.PauseState(), 100)
        self.assertFalse(unchanged)
        self.assertIsNone(same.kind)

    def test_unknown_values_are_not_paused(self) -> None:
        self.assertFalse(eye_care.pause_state_from_values("week", 10).is_active())
        self.assertFalse(eye_care.pause_state_from_values("8h", None).is_active())
        self.assertFalse(eye_care.pause_state_from_values("8h", True).is_active())
        self.assertFalse(eye_care.pause_state_from_values(None, 10).is_active())
        with self.assertRaises(ValueError):
            eye_care.start_pause("nope", time.time())

    def test_break_is_not_triggered_while_paused(self) -> None:
        self.assertFalse(
            eye_care.should_trigger_break(paused=True, break_open=False, due=True)
        )
        self.assertFalse(
            eye_care.should_trigger_break(paused=False, break_open=True, due=True)
        )
        self.assertFalse(
            eye_care.should_trigger_break(paused=False, break_open=False, due=False)
        )
        self.assertTrue(
            eye_care.should_trigger_break(paused=False, break_open=False, due=True)
        )

    def test_save_keeps_other_settings_and_roundtrips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            self._roundtrip_pause(path)

    def _roundtrip_pause(self, path: Path) -> None:
        original = {
            "interval_minutes": 15,
            "break_seconds": 20,
            "lock_workstation": False,
            "title": "护眼休息",
            "message": "远眺\n放松",
        }
        path.write_text(json.dumps(original, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        now = time.time()
        state = eye_care.start_pause("3d", now)
        eye_care.save_pause_state(path, state)
        self.assertFalse(path.with_name(path.name + ".tmp").exists())
        loaded = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["interval_minutes"], 15)
        self.assertEqual(loaded["title"], "护眼休息")
        self.assertEqual(loaded["message"], "远眺\n放松")
        self.assertFalse(loaded["lock_workstation"])
        self.assertEqual(loaded["pause_kind"], "3d")
        self.assertIsInstance(loaded["pause_until"], int)

        cfg = eye_care.load_config(path)
        self.assertEqual(cfg.interval_minutes, 15)
        self.assertEqual(cfg.pause_kind, "3d")
        self.assertEqual(cfg.pause_until, loaded["pause_until"])
        self.assertTrue(
            eye_care.pause_state_from_values(cfg.pause_kind, cfg.pause_until).is_active(now)
        )

        eye_care.save_pause_state(path, eye_care.PauseState())
        cleared = json.loads(path.read_text(encoding="utf-8"))
        self.assertIsNone(cleared["pause_kind"])
        self.assertIsNone(cleared["pause_until"])
        self.assertEqual(cleared["interval_minutes"], 15)
        self.assertEqual(cleared["message"], "远眺\n放松")

    def test_service_sync_keeps_saved_pause(self) -> None:
        """LaunchAgent 重拷源配置时，服务副本里的暂停不能被盖掉。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "config.json"
            dest = root / "service" / "config.json"
            dest.parent.mkdir()
            src.write_text(
                json.dumps({"interval_minutes": 15, "title": "护眼"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            dest.write_text(
                json.dumps(
                    {"interval_minutes": 20, "pause_kind": "permanent", "pause_until": None},
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            eye_care.sync_config_preserving_pause(src, dest)
            loaded = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(loaded["interval_minutes"], 15)
            self.assertEqual(loaded["title"], "护眼")
            self.assertEqual(loaded["pause_kind"], "permanent")
            self.assertIsNone(loaded["pause_until"])

            # 菜单里已经「恢复」的显式 null 不能被源配置里的旧暂停盖回去。
            dest.write_text(
                json.dumps({"interval_minutes": 20, "pause_kind": None, "pause_until": None})
                + "\n",
                encoding="utf-8",
            )
            src.write_text(
                json.dumps({"interval_minutes": 15, "pause_kind": "permanent", "pause_until": None})
                + "\n",
                encoding="utf-8",
            )
            eye_care.sync_config_preserving_pause(src, dest)
            resumed = json.loads(dest.read_text(encoding="utf-8"))
            self.assertIsNone(resumed["pause_kind"])
            self.assertEqual(resumed["interval_minutes"], 15)
            src.write_text(
                json.dumps({"interval_minutes": 15, "title": "护眼"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

            custom_src = root / "other.json"
            custom_dest = root / "service" / "other.json"
            custom_src.write_text('{"interval_minutes": 12}\n', encoding="utf-8")
            custom_dest.write_text(
                '{"interval_minutes": 12, "pause_kind": "8h", "pause_until": 1893456000}\n',
                encoding="utf-8",
            )
            eye_care.sync_config_preserving_pause(custom_src, custom_dest)
            custom = json.loads(custom_dest.read_text(encoding="utf-8"))
            self.assertEqual(custom["pause_kind"], "8h")
            self.assertEqual(custom["pause_until"], 1893456000)
            self.assertEqual(custom["interval_minutes"], 12)

    def test_removing_source_config_drops_interval_but_keeps_pause(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "missing.json"
            dest = root / "service.json"
            dest.write_text(
                json.dumps(
                    {
                        "interval_minutes": 5,
                        "pause_kind": "permanent",
                        "pause_until": None,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            eye_care.sync_config_preserving_pause(src, dest)
            loaded = json.loads(dest.read_text(encoding="utf-8"))
            self.assertNotIn("interval_minutes", loaded)
            self.assertEqual(loaded["pause_kind"], "permanent")

            bare = root / "bare.json"
            bare.write_text('{"interval_minutes": 5}\n', encoding="utf-8")
            eye_care.sync_config_preserving_pause(root / "also-missing.json", bare)
            self.assertFalse(bare.exists())

    def test_repo_default_config_is_not_paused(self) -> None:
        cfg = eye_care.load_config(eye_care.DEFAULT_CONFIG_PATH)
        self.assertIsNone(cfg.pause_kind)
        self.assertIsNone(cfg.pause_until)
        self.assertEqual(cfg.interval_minutes, 20)


if __name__ == "__main__":
    unittest.main()
