# Review records

One file per packet review: `P-<nn>.md`, containing the reviewer's verdict
block (APPROVE with head SHA, or REQUEST_CHANGES with numbered findings) and
the reviewer's own verification-run transcript. The coordinator writes an
approval token only when an APPROVE verdict is recorded here.
