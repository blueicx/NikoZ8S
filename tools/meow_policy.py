"""Host-side model of the planned Z8 mode/speed-aware shutter selector.

The model mirrors the safety gates used by the firmware wrapper:

* honour the stock sound-setting and busy gates;
* use an idle playback state before starting another clip;
* enforce an absolute scheduler deadline within one sound class;
* allow the first event after a class change through without carrying stale
  cadence state from the previous release mode.

It does not execute camera firmware or establish real-device playback.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


MIN_FAST_CADENCE_US = 100_000


class AudioClass(str, Enum):
    FULL_PHRASE = "full_phrase"
    COMPACT_PHRASE = "compact_phrase"
    SINGLE_MEOW = "single_meow"
    SHORT_MEOW = "short_meow"
    CHIRP = "chirp"


# The custom bank reuses five stock table entries that already belong to the
# shutter-sound path. Their resource getters will be redirected by the patch.
AUDIO_CLASS_TO_SOUND_ID: dict[AudioClass, int] = {
    AudioClass.FULL_PHRASE: 6,
    AudioClass.COMPACT_PHRASE: 13,
    AudioClass.SINGLE_MEOW: 17,
    AudioClass.SHORT_MEOW: 21,
    AudioClass.CHIRP: 25,
}

# Audible payload limits. These are design budgets until the user approves a
# base timbre and the derived clips are rendered.
AUDIO_DURATION_US: dict[AudioClass, int] = {
    AudioClass.FULL_PHRASE: 1_150_000,
    AudioClass.COMPACT_PHRASE: 806_000,
    AudioClass.SINGLE_MEOW: 310_000,
    AudioClass.SHORT_MEOW: 150_000,
    AudioClass.CHIRP: 50_000,
}

# The firmware dispatch stores this value as its absolute playback deadline.
# The chirp is intentionally shorter than its scheduler window: a 50 ms sound
# followed by a 50 ms quiet interval yields one audible event per 100 ms.
SCHEDULER_DURATION_US: dict[AudioClass, int] = {
    AudioClass.FULL_PHRASE: 1_150_000,
    AudioClass.COMPACT_PHRASE: 806_000,
    AudioClass.SINGLE_MEOW: 310_000,
    AudioClass.SHORT_MEOW: 150_000,
    AudioClass.CHIRP: MIN_FAST_CADENCE_US,
}


# (menu fps, stored property code) pairs read from the C 3.12 tables.
LOW_SPEED_CODES_TO_FPS = {
    0: 1,
    1: 2,
    2: 3,
    3: 4,
    4: 5,
    5: 6,
    7: 8,
    9: 10,
}

HIGH_SPEED_CODES_TO_FPS = {
    9: 10,
    11: 12,
    14: 15,
    19: 20,
}


class ReleaseMode(str, Enum):
    CL = "CL"
    CH = "CH"
    S = "S"
    C30 = "C30"
    C120 = "C120"
    C60 = "C60"
    C15 = "C15"


RAW_MODE_TO_RELEASE_MODE = {
    0: ReleaseMode.CL,
    1: ReleaseMode.CH,
    2: ReleaseMode.S,
    3: ReleaseMode.C30,
    4: ReleaseMode.C120,
    5: ReleaseMode.C60,
    6: ReleaseMode.C15,
}


@dataclass(frozen=True)
class CaptureContext:
    mode: ReleaseMode
    fps: Optional[int]
    continuous: bool


@dataclass(frozen=True)
class SelectorInput:
    raw_release_mode: Optional[int]
    low_speed_code: Optional[int]
    high_speed_code: Optional[int]
    sound_setting_code: int
    now_us: int
    playback_state: int
    playback_end_us: int
    last_sound_id: Optional[int] = None


@dataclass(frozen=True)
class RuntimeState:
    last_sound_id: Optional[int] = None


@dataclass(frozen=True)
class SelectorDecision:
    use_stock_selector: bool
    play: bool
    context: Optional[CaptureContext]
    audio_class: Optional[AudioClass]
    sound_id: Optional[int]
    scheduler_duration_us: int
    reason: str
    next_state: RuntimeState


def resolve_context(
    raw_release_mode: Optional[int],
    low_speed_code: Optional[int],
    high_speed_code: Optional[int],
) -> Optional[CaptureContext]:
    """Resolve a raw mode and the mode-relevant stored speed code."""

    if raw_release_mode not in RAW_MODE_TO_RELEASE_MODE:
        return None

    mode = RAW_MODE_TO_RELEASE_MODE[raw_release_mode]
    if mode is ReleaseMode.S:
        return CaptureContext(mode=mode, fps=None, continuous=False)
    if mode is ReleaseMode.CL:
        fps = LOW_SPEED_CODES_TO_FPS.get(low_speed_code)
        return (
            CaptureContext(mode=mode, fps=fps, continuous=True)
            if fps is not None
            else None
        )
    if mode is ReleaseMode.CH:
        fps = HIGH_SPEED_CODES_TO_FPS.get(high_speed_code)
        return (
            CaptureContext(mode=mode, fps=fps, continuous=True)
            if fps is not None
            else None
        )

    fixed_fps = {
        ReleaseMode.C30: 30,
        ReleaseMode.C120: 120,
        ReleaseMode.C60: 60,
        ReleaseMode.C15: 15,
    }[mode]
    return CaptureContext(mode=mode, fps=fixed_fps, continuous=True)


def choose_audio_class(context: CaptureContext) -> AudioClass:
    if not context.continuous:
        return AudioClass.FULL_PHRASE

    assert context.fps is not None
    if context.mode is ReleaseMode.CL:
        if context.fps <= 1:
            return AudioClass.COMPACT_PHRASE
        if context.fps <= 3:
            return AudioClass.SINGLE_MEOW
        if context.fps <= 6:
            return AudioClass.SHORT_MEOW
    return AudioClass.CHIRP


def event_divisor(fps: int) -> int:
    """Return ceil(100 ms / frame interval) for the intended cadence."""

    if fps <= 0:
        raise ValueError("fps must be positive")
    return max(
        1,
        (fps * MIN_FAST_CADENCE_US + 1_000_000 - 1) // 1_000_000,
    )


def decide(
    value: SelectorInput,
    state: RuntimeState = RuntimeState(),
) -> SelectorDecision:
    """Choose a custom clip, or request the stock selector as a fallback."""

    if value.sound_setting_code >= 5:
        return SelectorDecision(
            use_stock_selector=True,
            play=False,
            context=None,
            audio_class=None,
            sound_id=None,
            scheduler_duration_us=0,
            reason="stock_selector_preserves_sound_setting_gate",
            next_state=RuntimeState(),
        )

    context = resolve_context(
        value.raw_release_mode,
        value.low_speed_code,
        value.high_speed_code,
    )
    if context is None:
        return SelectorDecision(
            use_stock_selector=True,
            play=False,
            context=None,
            audio_class=None,
            sound_id=None,
            scheduler_duration_us=0,
            reason="invalid_mode_or_speed_fallback",
            next_state=RuntimeState(),
        )

    audio_class = choose_audio_class(context)
    sound_id = AUDIO_CLASS_TO_SOUND_ID[audio_class]
    scheduler_duration_us = SCHEDULER_DURATION_US[audio_class]

    busy = value.playback_state != 0
    # The firmware wrapper reads the current sound ID from a global. Keep the
    # explicit input snapshot authoritative, while retaining RuntimeState as a
    # convenience for host-only simulations that do not model that global.
    observed_sound_id = (
        value.last_sound_id
        if value.last_sound_id is not None
        else state.last_sound_id
    )
    class_changed = observed_sound_id != sound_id
    deadline_active = value.now_us < value.playback_end_us
    play = not busy and (
        not context.continuous or class_changed or not deadline_active
    )

    if busy:
        reason = "playback_busy"
    elif not context.continuous:
        reason = "single_shot_selected"
    elif class_changed:
        reason = "first_event_in_audio_class"
    elif deadline_active:
        reason = "deadline_guard"
    else:
        reason = "selected"

    next_state = (
        RuntimeState(last_sound_id=sound_id)
        if play
        else state
    )
    return SelectorDecision(
        use_stock_selector=False,
        play=play,
        context=context,
        audio_class=audio_class,
        sound_id=sound_id,
        scheduler_duration_us=scheduler_duration_us,
        reason=reason,
        next_state=next_state,
    )
