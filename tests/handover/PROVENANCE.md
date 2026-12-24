# Provenance of the handover example

`test_reference.py` and `fixture.json` are verbatim copies of the synthetic example supplied
with the owner's project handover (draft 1, BRIEF section 5). They were copied on 2026-12-21
and must not be edited here. If the handover changes, copy the new files and update the
digests below.

| File | SHA-256 |
|---|---|
| `test_reference.py` | `2ad690f29126b8f4d8f7215136b4555ba051ff2d7e12a95630356e9c88a4d5e3` |
| `fixture.json` | `52eab78f495bcbdc44b1f4b293b074ebbc1c9e7f26484ea959b0f0fecbc4a718` |

The example uses an invented reference target (`reference-binary-lsb0-crc32-v1`). It makes no
claim about PIN2DMD or ColorPrism byte compatibility. The library's own implementation
is checked against the same values in `tests/unit/test_targets.py` and
`tests/synthetic/test_first_session.py`; `tests/handover/test_digests.py` guards the copies.
