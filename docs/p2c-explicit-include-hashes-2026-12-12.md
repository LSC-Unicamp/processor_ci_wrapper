# P2-C explicit include-file hash guard

The flat wrapper config may opt in with `include_files`, a JSON list of source-root-relative file paths, for example `"include_files": ["include/width.vh"]`. Each listed file must exist as a regular file before staging. Absolute paths, parent or dot components, empty components, backslashes, missing files, symlink components, and duplicate paths are rejected. A present non-list value is rejected, including `null`.

The pre-staging `selected_input_hashes` snapshot now includes SHA-256 hashes of these exact file bytes. The existing post-validation and pre-promotion checks compare the same source paths and prevent replacement of a known-good wrapper if a listed file changes during validation. The config bytes and selected RTL source bytes remain in that snapshot. An absent `include_files` field preserves the previous input selection and wrapper command arguments.

This is an explicit file list, not include-graph discovery. `include_dirs` still supplies search directories to HDL tooling and does not select every file in those directories for hashing. The separate unlisted-header control continues to show that drift in an unlisted header can promote a candidate. File contents that change and return to their original bytes between checks are outside this byte-snapshot guard.

Focused test coverage uses the public wrapper route with mocked HDL preprocessing and validation: listed-header drift rejects promotion; an unchanged listed header promotes; legacy unlisted-header drift still promotes; malformed and unsafe lists reject before staging. No HDL tool, simulator, or model was run.
