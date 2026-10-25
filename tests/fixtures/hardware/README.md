# Physical evidence

`cgb-halt-tima-v2-unknown-revision.json` is the user's twelve-case transcription
of results photographed from one physical Nintendo Game Boy Color. The unit's
revision, photograph paths, capture date and cartridge metadata were not supplied
with that transcription. Those fields remain unknown. The photographs have not
been independently inspected or archived in this checkout.

ROM SHA-256 values pin the exact V2 suite; generation must reproduce those
hashes before its bytes can be used in the hardware-derived contract. The
contract pins the original dataset digest. It never writes this evidence and
never derives expected observations from an emulator.

Preserve this original record. Add photographic originals and hash/provenance
receipts separately when available; do not recompress or overwrite originals.
Any transcription correction requires a documented original/new value, reason,
photographic source and review, with the original record retained. Newly
identified units/revisions and repeated measurements belong in new evidence
records, not silently substituted results.

Screen values and completion labels are reported physical observations. The
FF55/FFF0 address is an inference from the value and sentinel design. The
return PC is reconstructed from the stored CPU-pushed high/low bytes. Cycle
timestamps and CPU bus callback traces come from emulators and are not physical
pin measurements. Unknown-revision evidence cannot establish separate CGB-C/E
qualification, even when both emulated profiles reproduce it.

`cgb-io-stack-v1-unknown-revision.json` separately preserves the user's
2026-10-25 transcription of twenty named photographs. All report completion;
only primary triplets, KEY1 and the two explicitly supplied raw POST sequences
are observations. The named originals were not located in the accessible
workspace/attachments/Pictures/Downloads, so no independent inspection,
archival copy or image hash is claimed. One completed photographed run per case
does not establish repeated cold launches. The earlier overlapping-text claim
was withdrawn by the user; it is not a reason to change the renderer or ROMs.

The V1 dataset distinguishes verified local hashes of the **intended** ROM
suite from the unverified identity of the binary actually executed in the
photographs. POST ordering is checked against the unchanged generator, renderer
and intended ROM bytes: 9000, 90A0, 90B0 after recovery. Raw POST and original
CPU-read VR remain separate. The dataset is digest-pinned by
`scripts/cgb_io_stack_observations.py`; add future image receipts, repeated runs
or transcription corrections separately, retaining this source record.
