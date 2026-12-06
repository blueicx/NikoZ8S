from __future__ import annotations

import pathlib
import re
import struct
import sys
import unittest

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs, CsInsn


REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "tools"))

import meow_selector as selector  # noqa: E402
from meow_policy import (  # noqa: E402
    AUDIO_CLASS_TO_SOUND_ID,
    AUDIO_DURATION_US,
    SCHEDULER_DURATION_US,
    AudioClass,
)


DISASSEMBLER = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def disassemble(data: bytes, address: int) -> list[CsInsn]:
    instructions = list(DISASSEMBLER.disasm(data, address))
    if b"".join(instruction.bytes for instruction in instructions) != data:
        raise AssertionError(f"not every byte at {address:#x} decoded as AArch64")
    return instructions


def instruction_at(
    instructions: list[CsInsn],
    address: int,
) -> CsInsn:
    for instruction in instructions:
        if instruction.address == address:
            return instruction
    raise AssertionError(f"no instruction at {address:#x}")


def branch_target(instruction: CsInsn) -> int:
    if "#0x" not in instruction.op_str:
        raise AssertionError(f"instruction has no absolute branch target: {instruction}")
    return int(instruction.op_str.rsplit("#0x", 1)[1], 16)


def immediate(instruction: CsInsn) -> int:
    match = re.search(r"#(0x[0-9a-f]+|\d+)", instruction.op_str)
    if match is None:
        raise AssertionError(f"instruction has no immediate: {instruction}")
    return int(match.group(1), 0)


def materialized_word(instructions: list[CsInsn], register: str) -> int:
    value = 0
    for instruction in instructions:
        if instruction.mnemonic not in {"mov", "movz", "movk"}:
            continue
        operands = instruction.op_str.split(",")
        if operands[0].strip() != register:
            continue
        amount = immediate(instruction)
        if instruction.mnemonic == "movk":
            shift_match = re.search(
                r"lsl #(0x[0-9a-f]+|\d+)",
                instruction.op_str,
            )
            shift = int(shift_match.group(1), 0) if shift_match else 0
            value |= amount << shift
        else:
            value = amount
    return value


def instructions_through_ret(
    code: selector.SelectorCode,
    start: int,
) -> list[CsInsn]:
    for end in range(start + 4, code.end + 1, 4):
        if code.bytes[
            end - 4 - code.start :
            end - code.start
        ] == b"\xc0\x03\x5f\xd6":
            return disassemble(
                code.bytes[start - code.start : end - code.start],
                start,
            )
    raise AssertionError(f"no ret after {start:#x}")


class SelectorCodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.code = selector.build_selector_code()
        cls.instructions = disassemble(cls.code.bytes, cls.code.start)

    def test_generated_stream_is_complete_and_fits_the_candidate_cave(
        self,
    ) -> None:
        self.assertEqual(len(self.code.bytes) % 4, 0)
        self.assertEqual(len(self.instructions), len(self.code.bytes) // 4)
        self.assertGreaterEqual(self.code.start, selector.CODE_CAVE_START)
        self.assertLessEqual(self.code.end, selector.CODE_CAVE_END)
        self.assertLessEqual(self.code.end, selector.PCM_BANK_START)
        self.assertEqual(
            {label for label in self.code.labels},
            {
                "selector_wrapper",
                "continuous_low",
                "continuous_high",
                "select_full",
                "select_compact",
                "select_single",
                "select_short",
                "select_chirp",
                "deadline_guard",
                "dispatch",
                "stock",
                "return",
                "duration_handler",
                *(f"duration_{item.value}" for item in AudioClass),
                *(f"address_{item.value}" for item in AudioClass),
                *(f"length_{item.value}" for item in AudioClass),
            },
        )
        for address in self.code.labels.values():
            self.assertEqual(address % 4, 0)
            self.assertIn(address, {item.address for item in self.instructions})

    def test_wrapper_preserves_abi_and_calls_the_stock_services(self) -> None:
        wrapper = self.code.labels["selector_wrapper"]
        return_site = self.code.labels["return"]

        self.assertEqual(
            [
                (
                    instruction_at(self.instructions, wrapper).mnemonic,
                    instruction_at(self.instructions, wrapper).op_str,
                ),
                (
                    instruction_at(self.instructions, wrapper + 4).mnemonic,
                    instruction_at(self.instructions, wrapper + 4).op_str,
                ),
                (
                    instruction_at(self.instructions, return_site).mnemonic,
                    instruction_at(self.instructions, return_site).op_str,
                ),
                (
                    instruction_at(self.instructions, return_site + 4).mnemonic,
                    instruction_at(self.instructions, return_site + 4).op_str,
                ),
                (
                    instruction_at(self.instructions, return_site + 8).mnemonic,
                    instruction_at(self.instructions, return_site + 8).op_str,
                ),
            ],
            [
                ("sub", "sp, sp, #0x20"),
                ("stp", "x19, x30, [sp, #0x10]"),
                ("ldp", "x19, x30, [sp, #0x10]"),
                ("add", "sp, sp, #0x20"),
                ("ret", ""),
            ],
        )

        calls = {
            branch_target(instruction)
            for instruction in self.instructions
            if instruction.mnemonic == "bl"
        }
        self.assertTrue(
            {
                selector.PLAYBACK_STATE_GETTER,
                selector.PROPERTY_GETTER,
                selector.SETTING_GETTER,
                selector.CLOCK_GETTER,
                selector.DISPATCH,
                selector.STOCK_SELECTOR,
            }.issubset(calls)
        )

    def test_mode_and_speed_branches_target_the_expected_selectors(self) -> None:
        wrapper = self.code.labels["selector_wrapper"]
        instructions = {
            instruction.address: instruction for instruction in self.instructions
        }

        self.assertEqual(
            branch_target(instruction_at(self.instructions, wrapper + 8)),
            selector.PLAYBACK_STATE_GETTER,
        )
        self.assertEqual(
            instructions[wrapper + 0x5C].mnemonic,
            "b.hi",
        )
        self.assertEqual(
            branch_target(instructions[wrapper + 0x5C]),
            self.code.labels["stock"],
        )
        self.assertEqual(
            branch_target(instructions[wrapper + 0x64]),
            self.code.labels["continuous_low"],
        )
        self.assertEqual(
            branch_target(instructions[wrapper + 0x6C]),
            self.code.labels["continuous_high"],
        )
        self.assertEqual(
            branch_target(instructions[wrapper + 0x74]),
            self.code.labels["select_full"],
        )
        self.assertEqual(
            branch_target(instructions[wrapper + 0x78]),
            self.code.labels["select_chirp"],
        )

        for address, target in (
            (
                self.code.labels["continuous_low"] + 0x0C,
                self.code.labels["select_compact"],
            ),
            (
                self.code.labels["continuous_low"] + 0x24,
                self.code.labels["select_chirp"],
            ),
            (
                self.code.labels["continuous_high"] + 0x28,
                self.code.labels["select_chirp"],
            ),
        ):
            self.assertEqual(branch_target(instructions[address]), target)

    def test_duration_handler_keeps_stock_fallback_and_exact_milliseconds(
        self,
    ) -> None:
        handler = self.code.duration_handler
        fallback = instruction_at(self.instructions, handler + 5 * 8)
        self.assertEqual(fallback.mnemonic, "b")
        self.assertEqual(
            branch_target(fallback),
            selector.STOCK_DURATION_BODY,
        )

        for index, audio_class in enumerate(AudioClass):
            sound_id = AUDIO_CLASS_TO_SOUND_ID[audio_class]
            compare = instruction_at(
                self.instructions,
                handler + index * 8,
            )
            branch = instruction_at(
                self.instructions,
                handler + index * 8 + 4,
            )
            self.assertEqual(compare.mnemonic, "cmp")
            self.assertEqual(immediate(compare), sound_id)
            self.assertEqual(branch.mnemonic, "b.eq")
            self.assertEqual(
                branch_target(branch),
                self.code.labels[f"duration_{audio_class.value}"],
            )

            result = self.code.labels[f"duration_{audio_class.value}"]
            materialize = instruction_at(self.instructions, result)
            self.assertEqual(materialize.mnemonic, "mov")
            self.assertEqual(
                immediate(materialize),
                SCHEDULER_DURATION_US[audio_class] // 1_000,
            )
            self.assertEqual(
                instruction_at(self.instructions, result + 4).mnemonic,
                "ret",
            )

    def test_resource_getters_return_the_expected_pcm_addresses_and_lengths(
        self,
    ) -> None:
        expected_address = selector.PCM_BANK_START
        for audio_class in AudioClass:
            address_handler = self.code.resource_address_handlers[audio_class]
            address_instructions = instructions_through_ret(
                self.code,
                address_handler,
            )
            self.assertEqual(
                materialized_word(address_instructions, "x0"),
                expected_address,
            )
            self.assertEqual(address_instructions[-1].mnemonic, "ret")

            length_handler = self.code.resource_length_handlers[audio_class]
            length_instructions = instructions_through_ret(
                self.code,
                length_handler,
            )
            self.assertEqual(
                materialized_word(length_instructions, "w0"),
                selector.DESIGN_PCM_BYTES[audio_class],
            )
            self.assertEqual(length_instructions[-1].mnemonic, "ret")
            expected_address += selector.DESIGN_PCM_BYTES[audio_class]
            expected_address = (expected_address + 0xFF) & ~0xFF


class FirmwareLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.layout = selector.build_firmware_layout()

    def _patch(self, purpose_fragment: str) -> selector.PatchWindow:
        matches = [
            patch
            for patch in self.layout.patches
            if purpose_fragment in patch.purpose
        ]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def test_patch_windows_do_not_overlap(self) -> None:
        ordered = sorted(self.layout.patches, key=lambda patch: patch.offset)
        for left, right in zip(ordered, ordered[1:]):
            self.assertLessEqual(
                left.offset + len(left.data),
                right.offset,
                (left.purpose, right.purpose),
            )

    def test_loader_and_entry_redirections_have_exact_targets(self) -> None:
        loader = self._patch("extend loaded text/data copy")
        self.assertEqual(
            loader.offset,
            selector.TEXT_COPY_END_SITE - selector.IMAGE_BASE,
        )
        loader_instructions = disassemble(loader.data, selector.TEXT_COPY_END_SITE)
        self.assertEqual(len(loader_instructions), 2)
        self.assertEqual(
            materialized_word(loader_instructions, "x8"),
            selector.PCM_BANK_END,
        )

        duration = self._patch("redirect custom sound IDs")
        duration_instruction = disassemble(
            duration.data,
            selector.DURATION_ESTIMATOR,
        )[0]
        self.assertEqual(duration_instruction.mnemonic, "b")
        self.assertEqual(
            branch_target(duration_instruction),
            self.layout.code.duration_handler,
        )

        call_patches = [
            patch
            for patch in self.layout.patches
            if "redirect shutter selector call" in patch.purpose
        ]
        self.assertEqual(len(call_patches), 2)
        for patch, address in zip(
            call_patches,
            selector.SELECTOR_CALL_SITES,
        ):
            instruction = disassemble(patch.data, address)[0]
            self.assertEqual(instruction.mnemonic, "bl")
            self.assertEqual(
                branch_target(instruction),
                self.layout.code.labels["selector_wrapper"],
            )

    def test_resource_table_windows_point_to_the_generated_getters(self) -> None:
        for audio_class in AudioClass:
            sound_id = AUDIO_CLASS_TO_SOUND_ID[audio_class]
            table_index = sound_id - 1
            address_patch = next(
                patch
                for patch in self.layout.patches
                if patch.offset
                == selector.ADDRESS_TABLE
                - selector.IMAGE_BASE
                + table_index * 8
            )
            length_patch = next(
                patch
                for patch in self.layout.patches
                if patch.offset
                == selector.LENGTH_TABLE
                - selector.IMAGE_BASE
                + table_index * 8
            )
            self.assertEqual(
                struct.unpack("<Q", address_patch.data)[0],
                self.layout.code.resource_address_handlers[audio_class],
            )
            self.assertEqual(
                struct.unpack("<Q", length_patch.data)[0],
                self.layout.code.resource_length_handlers[audio_class],
            )

    def test_upstream_raw_cave_and_custom_pcm_ranges_are_disjoint(self) -> None:
        self.assertLessEqual(
            selector.UPSTREAM_RAW_CODE_CAVE_END,
            self.layout.code.start,
        )
        self.assertLessEqual(
            self.layout.code.end,
            self.layout.pcm_bank_start,
        )
        self.assertLessEqual(
            self.layout.pcm_bank_end,
            selector.PCM_BANK_END,
        )
        self.assertLessEqual(
            selector.UPSTREAM_RAW_CODE_CAVE_END,
            self.layout.code.start,
        )
        self.assertEqual(
            selector.summarize_layout()["text_copy_end"],
            f"0x{selector.PCM_BANK_END:08x}",
        )

    def test_pcm_byte_budgets_match_the_48khz_stereo_s16le_durations(
        self,
    ) -> None:
        bytes_per_second = 48_000 * 2 * 2
        for audio_class, byte_count in selector.DESIGN_PCM_BYTES.items():
            with self.subTest(audio_class=audio_class):
                self.assertEqual(
                    byte_count * 1_000_000 // bytes_per_second,
                    AUDIO_DURATION_US[audio_class],
                )


if __name__ == "__main__":
    unittest.main()
