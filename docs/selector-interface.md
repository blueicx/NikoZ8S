# Mode-aware shutter-selector interface

This document fixes the boundary between the C 3.12 sound selector and the
planned custom "meow" payload. It is a static-analysis design target, not a
flashable firmware change or a real-camera result.

## Existing selector

The stock selector starts at `0x40f9ce08`. A binary-wide scan finds exactly two
direct calls:

```text
0x40f80c64  bl 0x40f9ce08
0x40f80f14  bl 0x40f9ce08
```

Both sites are reached from the capture-sound path. The surrounding code calls
the stock state getter at `0x40f9d0ec` and avoids starting another request while
the state is nonzero.

The selector itself reads:

| Input | Property or state |
|---|---|
| User shutter-sound setting | `0x2006101` |
| Release mode | `0x2126` |
| Runtime playback state | `0xa03bc7010` |
| Absolute playback end time | `0xa03bc7018` |

The normal mode callback reads the release mode through `0x406a6e24`. The CL
and CH consumers read their stored speed codes through `0x408564ec`, using
properties `0x6001721` and `0x60017bd`.

The dispatcher obtains the current clock with `0x40c7c778`, asks the stock
duration estimator at `0x40e31718` for a deadline value, converts that value to
microseconds, and stores the absolute end time:

```text
0x40f9cf48  add   x0, sp, #8
0x40f9cf50  bl    0x40c7c778
0x40f9cf58  bl    0x40e31718
0x40f9cf70  umaddl x8, w0, w9, x8   ; w9 = 1000
0x40f9cf9c  str   x8, [x10]         ; 0xa03bc7018
```

This provides a real deadline guard. Its static meaning is established; the
accuracy of the stock duration estimate for the final custom PCM asset still
has to be checked when the resource layout is built.

## Wrapper behavior

The installation candidate redirects both selector calls to a new AArch64
wrapper. The wrapper follows this order:

1. Recheck the stock playback-busy state.
2. Read the stock shutter-sound setting and fall back to the unchanged selector
   when it is mute/unsupported.
3. Read release mode, then the relevant CL or CH speed code.
4. Choose a sound class from whether the release is continuous and, where
   applicable, its actual frame rate.
5. For a fast class, read `0xa03bc700c` (last sound ID) and
   `0xa03bc7018` (absolute playback end).
6. Dispatch immediately when the sound class changes; otherwise suppress the
   request until the clock reaches the stored playback end.
7. Preserve the stock dispatch, mute gate and completion handling.

The two stock selector call sites already perform a state check. The wrapper
repeats the busy check because its deadline logic must remain correct if the
surrounding call sequence changes or another hook is added.

The 50 ms chirp uses the stock duration entry to publish a 100 ms playback
deadline. This creates a 100 ms minimum audible-event interval without a new
persistent burst counter.

## Host policy model

[`tools/meow_policy.py`](../tools/meow_policy.py) implements the same decision
rules without firmware dependencies. It resolves these stored speed codes:

```text
CL stored code -> fps
0->1, 1->2, 2->3, 3->4, 4->5, 5->6, 7->8, 9->10

CH stored code -> fps
9->10, 11->12, 14->15, 19->20
```

Within one sound class, the model uses the same absolute deadline as the
firmware wrapper. The first event after a mode or sound-class change is allowed,
and subsequent continuous frames are suppressed until the deadline. This
avoids adding a mutable global and follows the stock dispatcher's state.

Run the policy tests with:

```powershell
$env:PYTHONPATH='D:\NIK\tools\python'
python -m unittest discover -s .\tests -v
```

## Generated C 3.12 layout

```text
custom code:       0x40980000..0x40980258  (600 bytes)
upstream RAW code: 0x40960000..0x40970000  (disjoint)
custom PCM bank:   0x409a0000..0x40a20000  (reserved; payload pending approval)
```

The generated layout has 15 patch windows: the selector block, the loader copy
end, the duration entry, two selector call sites, and ten resource-table
pointers. Five getters return the custom PCM address and five return its exact
u32 byte length.

The loader patch at `0x1024d8c` extends the copied text/data range to
`0x40a20000`. Upstream RAW pre-capture currently changes the same site to end
at `0x40970000`. A combined build must write the final `0x40a20000` form once;
applying the two recipes sequentially without merging that site is invalid.

`tools/audit_combined_loader.py` confirms that this is the only structural
window overlap against the pinned upstream recipe. The merge is not currently
approved: the refreshed upstream profile is `z8-c311-precapture-v4` and its
accepted loader-input hashes do not match the reviewed C 3.12 component. The
audit therefore reports `blocked_by_upstream_base_mismatch`.

`tools/validate_c0312_layout.py` checks a user-supplied decoded C 3.12
component against the expected component SHA-256, zero-filled cave bytes,
stock branches and table entries. The generated report is
[`reports/c0312-layout.json`](../reports/c0312-layout.json), and the complete
wrapper disassembly is
[`reports/c0312-selector.disasm.txt`](../reports/c0312-selector.disasm.txt).

## Remaining work

- Approve or replace the candidate "meow" timbre before generating PCM.
- Obtain a reviewed upstream C 3.12 RAW recipe, or separately port and validate
  the C 3.11 patch.
- Produce a modified package only after the final PCM assets exist.
- Keep package integrity, emulator behavior and real-camera acceptance as
  separate claims.
