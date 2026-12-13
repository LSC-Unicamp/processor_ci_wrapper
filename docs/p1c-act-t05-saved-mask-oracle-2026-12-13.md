# Saved ACT T05 selected and preserved byte oracle

This source-only checkpoint replays the immutable mapped `I-sb-00` and
`I-sh-00` receipts. The test pins their compressed report SHA-256 values
(`7b78be18a9edd5ae4bde509c290c863d0d5e1ca60e90bdbace44562d9fd0bb8d`
and `3f1d498a3f9041be30f9ee661b27cf378ef1f0bf45cc4e056d6476cb67151ae3`)
before reading them and uses the existing pinned ACT preflight for images and
independently generated Sail signature words. No HDL or converter ran.

The saved SB response edges exercise masks `1/2/4/8`; SH exercises `3/C`.
The normalized accepted-DATA/RVFI comparison matches all 170 SB stores and
166 SH stores. The bytes actually written within the signature range match
all 103 selected SB bytes and 198 selected SH bytes against Sail. Replaying
the masked bus writes from the initial image matches the saved final RAM,
including omitted lanes. Changing a selected bus-write byte fails the Sail
comparison; changing an omitted final byte fails RAM replay. Two focused
source-only tests passed. The original `I-sb-00` HDL receipt remains
`captured_nonpass` under its old comparator; the later corrected saved replay
is the positive evidence. No result here proves a cross-word SH, an
independently enumerated accepted-event sequence, or another topology.
