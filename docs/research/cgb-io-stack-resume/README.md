# Resumed IO-stack evidence, 2026-10-26

See [the investigation report](../../cgb-io-stack-resumed-investigation.md).
This is diagnostic evidence, not an adopted production schedule or a physical
expectation update. The original physical fixture and all V1 binaries are
unchanged; no private firmware, commercial ROM or reference implementation is
included here.

* `v1-comparison.json`: all twenty intended ROM hashes/photo mappings, both
  software profiles, unchanged GBB before/after, SameBoy, separate physical and
  software POST. Physical records remain the external transcription.
* `bounded-observations.json`: selected raw-event summaries from the baseline
  and three isolated current-source hypotheses. Source/commit and raw trace
  hashes identify the runs. Clocks are emulator half-dots, not measured buses.
* `historical-source-identities.json`, `lcdc-history-first.json`,
  `mealybug-history.json`: independently repeated `7e04c21`/`fb9f694` control;
  cached core sources/headers were verified against detached worktrees before
  freshly linking probes. Both hardware profiles are retained.
* `v2-predictions.json`: sixteen new owned ROM identities and both emulators'
  software-only predictions, explicitly without physical expected values.
* `clean-tools-check.json`: all sixteen bytestrings reproduce with committed
  dependencies, independent of incoming dirty research scripts.
* `validation.json`: exact scope, source, fresh counts, sanitizer options,
  genuine legacy state counts, unchanged commercial comparisons and raw JUnit
  hashes. The two strict physical groups remain failed.
* `*-selection.txt`, `qualification-union.txt`: actual disjoint native/audio/
  portable runs, full union including the added Python generator, and the
  unchanged selected sanitizer scope. These do not exclude or waive a gate.
* `private-prerequisites.json`: missing strict transaction prerequisites,
  recording presence only, never credentials.

Raw logs, binaries, original full-boot reports, trace source copies and generated
ROMs remain under ignored `build-cgb-io-stack-resume/`. Earlier historical red
runs and archived schedule patches remain in `../cgb-io-stack-checkpoint/` and
its documented ignored evidence roots. No original photograph was available or
archived here. No V2 physical execution has occurred in this environment.
