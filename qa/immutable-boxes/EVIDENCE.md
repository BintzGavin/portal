# Immutable nominal boxes and checked recursive results

The exact selected compiler adds local typed and graph-v1 immutable nominal
boxes and one checked result layer for boxes or box-containing nominal values.
Only explicit box edges break inline layout cycles. Box reads return values,
not writable references. Region promotion preserves immutable sharing.

The original public synthetic pricing and directory applications and a checked
assembly-result example passed exact native output. An iterative promotion of
20,000 boxes, tracked cleanup, snapshot semantics, targeted refusals and legacy
generated-C parity passed. A real cross-module graph edit/restore sequence
recompiled changed objects and reused unchanged/restored objects. Both
extracted managed source/GCC and image/Clang installations passed these
controls and actual upgrade, rollback and reselection. See
[installed qualification](installed-lifecycle.json).

The separately frozen independent BOM application passed four native and four
tracked typed/graph rows on exact candidate source. Its private fixtures are
not included. No new native ABI, classic, mutable, unsupported wrapper,
generic/callable/worker/native/retained/policy coexistence or performance claim.
