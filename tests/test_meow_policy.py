from __future__ import annotations

import pathlib
import sys
import unittest


REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "tools"))

from meow_policy import (  # noqa: E402
    AUDIO_CLASS_TO_SOUND_ID,
    AUDIO_DURATION_US,
    AudioClass,
    ReleaseMode,
    RuntimeState,
    SCHEDULER_DURATION_US,
    SelectorInput,
    decide,
    resolve_context,
)


def make_input(
    *,
    mode: int | None,
    now_us: int,
    low: int | None = 0,
    high: int | None = 9,
    sound: int = 0,
    playback_state: int = 0,
    playback_end_us: int = 0,
    last_sound_id: int | None = None,
) -> SelectorInput:
    return SelectorInput(
        raw_release_mode=mode,
        low_speed_code=low,
        high_speed_code=high,
        sound_setting_code=sound,
        now_us=now_us,
        playback_state=playback_state,
        playback_end_us=playback_end_us,
        last_sound_id=last_sound_id,
    )


class ContextTests(unittest.TestCase):
    def test_all_property_codes_resolve_to_menu_rates(self) -> None:
        expected_low = {
            0: 1,
            1: 2,
            2: 3,
            3: 4,
            4: 5,
            5: 6,
            7: 8,
            9: 10,
        }
        expected_high = {9: 10, 11: 12, 14: 15, 19: 20}

        for code, fps in expected_low.items():
            context = resolve_context(0, code, None)
            self.assertIsNotNone(context)
            self.assertEqual(context.mode, ReleaseMode.CL)
            self.assertEqual(context.fps, fps)

        for code, fps in expected_high.items():
            context = resolve_context(1, None, code)
            self.assertIsNotNone(context)
            self.assertEqual(context.mode, ReleaseMode.CH)
            self.assertEqual(context.fps, fps)

    def test_fixed_modes_and_single_shot(self) -> None:
        self.assertEqual(resolve_context(2, None, None).mode, ReleaseMode.S)
        self.assertEqual(resolve_context(3, None, None).fps, 30)
        self.assertEqual(resolve_context(4, None, None).fps, 120)
        self.assertEqual(resolve_context(5, None, None).fps, 60)
        self.assertEqual(resolve_context(6, None, None).fps, 15)

    def test_invalid_mode_or_speed_is_sent_to_stock_selector(self) -> None:
        decision = decide(make_input(mode=99, now_us=100))
        self.assertTrue(decision.use_stock_selector)
        self.assertEqual(decision.reason, "invalid_mode_or_speed_fallback")

        decision = decide(make_input(mode=0, low=6, now_us=100))
        self.assertTrue(decision.use_stock_selector)


class PolicyTests(unittest.TestCase):
    def test_class_sound_id_and_scheduler_budget_by_mode_and_speed(self) -> None:
        cases = [
            (2, None, None, AudioClass.FULL_PHRASE),
            (0, 0, None, AudioClass.COMPACT_PHRASE),
            (0, 1, None, AudioClass.SINGLE_MEOW),
            (0, 2, None, AudioClass.SINGLE_MEOW),
            (0, 3, None, AudioClass.SHORT_MEOW),
            (0, 5, None, AudioClass.SHORT_MEOW),
            (0, 7, None, AudioClass.CHIRP),
            (0, 9, None, AudioClass.CHIRP),
            (1, None, 9, AudioClass.CHIRP),
            (1, None, 11, AudioClass.CHIRP),
            (1, None, 14, AudioClass.CHIRP),
            (1, None, 19, AudioClass.CHIRP),
            (6, None, None, AudioClass.CHIRP),
            (3, None, None, AudioClass.CHIRP),
            (5, None, None, AudioClass.CHIRP),
            (4, None, None, AudioClass.CHIRP),
        ]
        now = 1_000_000
        for mode, low, high, expected_class in cases:
            with self.subTest(mode=mode, low=low, high=high):
                decision = decide(
                    make_input(mode=mode, low=low, high=high, now_us=now)
                )
                self.assertFalse(decision.use_stock_selector)
                self.assertTrue(decision.play)
                self.assertEqual(decision.audio_class, expected_class)
                self.assertEqual(
                    decision.sound_id,
                    AUDIO_CLASS_TO_SOUND_ID[expected_class],
                )
                self.assertEqual(
                    decision.scheduler_duration_us,
                    SCHEDULER_DURATION_US[expected_class],
                )

    def _simulate_frames(
        self,
        *,
        mode: int,
        fps: int,
        frame_count: int,
        low: int | None = None,
        high: int | None = None,
    ) -> tuple[list[int], RuntimeState]:
        state = RuntimeState()
        playback_end_us = 0
        requested = []
        start_us = 1_000_000
        period_us = 1_000_000 / fps
        for frame in range(frame_count):
            now_us = start_us + int(round(frame * period_us))
            decision = decide(
                make_input(
                    mode=mode,
                    low=low,
                    high=high,
                    now_us=now_us,
                    playback_end_us=playback_end_us,
                    last_sound_id=state.last_sound_id,
                ),
                state,
            )
            if decision.play:
                requested.append(frame)
                playback_end_us = now_us + decision.scheduler_duration_us
            state = decision.next_state
        return requested, state

    def test_fast_modes_use_the_deadline_as_the_burst_cadence(self) -> None:
        cases = [
            (6, 15, 9, [0, 2, 4, 6, 8]),
            (3, 30, 13, [0, 3, 6, 9, 12]),
            (5, 60, 19, [0, 6, 12, 18]),
            (4, 120, 25, [0, 12, 24]),
        ]
        for mode, fps, frames, expected in cases:
            with self.subTest(mode=mode):
                requested, _ = self._simulate_frames(
                    mode=mode,
                    fps=fps,
                    frame_count=frames,
                )
                self.assertEqual(requested, expected)

    def test_high_speed_cadence_uses_the_same_100ms_window(self) -> None:
        ch10, _ = self._simulate_frames(
            mode=1,
            fps=10,
            frame_count=5,
            high=9,
        )
        ch12, _ = self._simulate_frames(
            mode=1,
            fps=12,
            frame_count=7,
            high=11,
        )
        ch20, _ = self._simulate_frames(
            mode=1,
            fps=20,
            frame_count=9,
            high=19,
        )
        self.assertEqual(ch10, [0, 1, 2, 3, 4])
        self.assertEqual(ch12, [0, 2, 4, 6])
        self.assertEqual(ch20, [0, 2, 4, 6, 8])

    def test_class_change_bypasses_stale_deadline(self) -> None:
        first = decide(make_input(mode=4, now_us=1_000_000))
        self.assertTrue(first.play)

        changed = decide(
            make_input(
                mode=2,
                now_us=1_050_000,
                playback_end_us=1_100_000,
                last_sound_id=first.next_state.last_sound_id,
            ),
            first.next_state,
        )
        self.assertTrue(changed.play)
        self.assertEqual(changed.context.mode, ReleaseMode.S)
        self.assertEqual(changed.reason, "single_shot_selected")

    def test_same_class_respects_deadline(self) -> None:
        first = decide(make_input(mode=4, now_us=1_000_000))
        second = decide(
            make_input(
                mode=4,
                now_us=1_050_000,
                playback_end_us=1_100_000,
                last_sound_id=first.next_state.last_sound_id,
            ),
            first.next_state,
        )
        self.assertFalse(second.play)
        self.assertEqual(second.reason, "deadline_guard")

    def test_busy_and_deadline_guards_suppress_playback(self) -> None:
        busy = decide(
            make_input(mode=2, now_us=1_000_000, playback_state=1)
        )
        self.assertFalse(busy.play)
        self.assertEqual(busy.reason, "playback_busy")

        deadline = decide(
            make_input(
                mode=4,
                now_us=1_000_000,
                playback_end_us=1_000_001,
                last_sound_id=AUDIO_CLASS_TO_SOUND_ID[AudioClass.CHIRP],
            )
        )
        self.assertFalse(deadline.play)
        self.assertEqual(deadline.reason, "deadline_guard")

    def test_sound_setting_gate_falls_back_to_stock(self) -> None:
        decision = decide(make_input(mode=2, now_us=1_000_000, sound=5))
        self.assertTrue(decision.use_stock_selector)
        self.assertEqual(
            decision.reason,
            "stock_selector_preserves_sound_setting_gate",
        )

    def test_audible_lengths_fit_scheduler_windows(self) -> None:
        for audio_class in AudioClass:
            with self.subTest(audio_class=audio_class):
                self.assertLessEqual(
                    AUDIO_DURATION_US[audio_class],
                    SCHEDULER_DURATION_US[audio_class],
                )


if __name__ == "__main__":
    unittest.main()
