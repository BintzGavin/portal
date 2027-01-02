# Owning maps of immutable boxed values
The selected compiler adds owning mutable string-keyed and signed-i64-keyed
maps of immutable concrete boxes or ordinary box-containing nominal values.
The public synthetic catalog uses ordinary generic lookup and storage,
checked/direct returns, child region promotion, deferred alias mutation,
and independent key snapshots/ranges. Its exact output matches the previous
RC106 indexed-vector workaround; the direct map avoids parallel collections
and manual slot management. In the measured example, direct map source is
2,683 bytes versus 3,435 bytes for the workaround; no speed claim.
The public key-cache, shared 10,000-node graph, and growth/churn fixtures
qualify key removal, stable snapshots, alias-preserving promotion and tracked
cleanup. Extracted managed source/GCC and image/Clang installations passed
native and tracked fixtures, unchanged ordinary map and box-vector native
outputs and emitted C, targeted refusals, real graph incremental edit/restore
and upgrade, rollback and reselection. See
[installed qualification](installed-lifecycle.json).
Two separately frozen independent applications passed eight native and eight
tracked rows on exact candidate source; stock RC106 refused the new feature
in four corresponding controls. Their private fixtures are not included and
were not rerun through the extracted installer in this public qualification.
No arbitrary key type, accumulator, nested or nominal-field collections,
serialization, generic records, foreign ABI, classic, mutable box references,
callable/worker/native/retained/policy coexistence expansion or performance claim.
