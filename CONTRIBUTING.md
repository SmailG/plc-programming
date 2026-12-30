# Contributing

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Report security issues
privately, as described in [SECURITY.md](SECURITY.md). Pull requests use the template in
`.github/`; a maintainer reviews and merges them.

## Layout

| Path | Role |
|---|---|
| `skills/<name>/SKILL.md` | One skill each; `references/` holds the detail a skill loads on demand, `assets/` the templates |
| `agents/plc-reviewer.md` | Read-only reviewer used by `/plc-programming:review` |
| `hooks/hooks.json` | PostToolUse hook that runs the validator on every file Claude writes or edits |
| `scripts/plc_validate.py` | Validator CLI and hook entry point |
| `scripts/codesys_project.py` | Offline reader for CODESYS 3.5 / Machine Expert `.project` files (`list`, `st`, `dump-st`, `graph`, `info`, `diff`, `xref`); `scripts/codesysproj/` holds `binary.py` (varint, string table), `project.py` (objects, kinds, text), `graph.py` (LD/FBD records) and `graphview.py` (their text and JSON), `export.py` (`dump-st`), `buildinfo.py` (`info`), `diff.py` (`diff`), `xref.py` and `stscan.py` (`xref`) |
| `scripts/wincc_binvalues.py` | Offline decoder and CLI for WinCC 7 Tag Logging fast-archive blocks (`TagCompressed.BinValues` to CSV) |
| `scripts/lsc_stream.py` | Offline summary CLI for a LOGO!Soft Comfort file: classifies it (plain, encrypted, zip, unknown) and prints what a plain one holds; prints only class names, version fields and zip member names from a file, escaped and cut |
| `scripts/lscstream/` | The reader behind it. `reader.py`, `byte_reader.py` (bounded reads and the budget on stored values), `model.py`, `container.py`, `errors.py`: the plain file's Java serialization stream parsed iteratively. `circuit.py` (circuit out of the stream), `circuit_comments.py` (terminal names and comments), `circuit_tables.py` (classes, terminals, generations), `circuit_params.py` (the few decoded parameters, `?` for the rest), `circuit_model.py`, `logospec_text.py` (writer), `circuit_compare.py` (design against file), `output.py` (the -o file and a standard output that is gone) |
| `scripts/lsc_to_logospec.py` | Converts a plain `.lsc` FBD to `.logospec` (exit 0 everything expressible read, 1 with unknowns, 2 refused) and `--compare`s a design with it (exit 0 identical, 1 differences, 3 no difference but items not compared, 2 could not compare); [lsc-reader.md](skills/siemens-logo/references/lsc-reader.md) |
| `scripts/plccheck/` | One module per format (`st.py`, `plcopen.py`, `simaticml.py`, `twincat.py`, `logix.py`, `logo.py` (rules; `logo_parse.py` reads the lines, `logo_refs.py` checks one connection, `logo_blocks.py` the `;` fields and input counts of a block, `logo_graph.py` finds feedback loops and unwritten flags, `logo_data.py` holds the tables), `schneider.py`, `iec61499.py`, `aml.py`, `dexpi.py`, `tabular.py`); `findings.py` holds the finding type, `xmlutil.py` the line-numbered XML parser |
| `tests/` | `test_skill_commands.py` (script paths in the skills), `test_st.py`, `test_formats.py` (validator rules), `test_logo.py`, `test_logo_checks.py`, `test_logo_flags.py`, `test_logo_inputs.py` (LG009), `test_logo_time.py` (times and `T=B<n>`), `test_logo_keys.py` (which keys warn, the `?` placeholder), `test_logo_review.py` (module totals, IO lines, M8, the totals line), `test_logo_params.py` (parameters, LG008, data log, block numbers, `LOGO 9`) and `test_logo_edges.py` (header spelling, open sources, bounded messages, the example's arming delay), all of them for the LOGO! circuit spec checker, with `logo_support.py` holding the helpers of the last three; `test_logo_table.py` (its function, limit, base and module tables against `functions.md` and `generations-and-hardware.md`) and `test_logo_rule_tables.py` (the rule list in the format reference, both skills and the README), `test_codesys_project.py` and `test_codesys_tools.py` (the `.project` reader and its `info`, `diff` and `xref`, on synthetic projects only), `test_codesys_hardening.py` (hostile and damaged `.project` input and the reader's CLI contracts, synthetic projects only), `test_linear_xml.py`, `test_linear_aml.py` and `test_linear_text.py` (CPU-time scaling and ordering of the format checkers on crafted input; `linear_support.py` holds their ratio helper, the clock and XML builders), `test_wincc_binvalues.py` (the WinCC archive decoder and its CLI, on synthetic blocks built by an encoder inside the test), `test_lsc_stream.py`, `test_lsc_classify.py`, `test_lsc_queries.py`, `test_lsc_hostile.py`, `test_lsc_limits.py`, `test_lsc_budget.py` (the parse budget), `test_lsc_zip.py`, `test_lsc_zip_caps.py` (compression methods, zip64, member count, inflated bytes), `test_lsc_cli.py`, `test_lsc_cli_caps.py` and `test_linear_lsc.py` (the LOGO!Soft Comfort file reader `scripts/lscstream/` and `scripts/lsc_stream.py`: streams built by the encoder in `lsc_synth.py`, damaged and hostile input, the summary CLI, CPU-time scaling), `test_lsc_circuit.py`, `test_lsc_params.py`, `test_lsc_guards.py`, `test_lsc_caps.py`, `test_lsc_sinks.py` (every place file text reaches the spec, parsed back), `test_lsc_sources.py` (sources outside the block list, block 0, unconfirmed mappings, settings not read), `test_lsc_survivors.py`, `test_lsc_compare.py`, `test_lsc_compare_unknowns.py` (what a compare lists as not compared), `test_lsc_compare_design.py` (a design must pass the validator's errors), `test_lsc_to_logospec.py`, `test_lsc_cli_args.py` (arguments, encodings, crashes), `test_lsc_circuit_tables.py` (the table against `functions.md`), `test_lsc_raw.py` (the raw stored values), `test_lsc_text.py` (the helpers file text goes through), `test_lsc_carried.py` (what once left the converter without a mark), `test_lsc_compare_words.py` (words, references and device-flag names in a compare), `test_lsc_output.py` (the -o file, redirected and closed output, the sizes), `test_lsc_zip_shared.py` (entries that share bytes, a zip inside a zip), `test_lsc_names.py` (repeated member names, cut and cleaned names, quoting), `test_lsc_corners.py` (behaviours nothing else pins), `test_lsc_circuit_linear.py` and `test_lsc_shared_linear.py` (the converter and compare: circuits built by `lsc_circuit_synth.py` from invented class layouts, and the time when many blocks share one large object), `test_lsc_corpus.py` and `test_lsc_convert_corpus.py` (opt-in with `LSC_SAMPLES=<dir>`: real files, never committed), `test_directory_edition.py` (the edition without hooks: complete, nothing that runs by itself, no broken path, within the directory's file rules, and `publish.sh` against a local remote), `test_skills.py` (frontmatter, pre-approved commands, reference contents lists, templates, every `iecst` block lints clean) |
| `tools/directory/` | The edition for Anthropic's plugin directory: `build.py` copies the plugin without its hooks, with the `README.md` beside it; `publish.sh` pushes the result to the `directory` branch, which CI does after the checks pass on `main`. Never edit that branch. `docs/assets/icon.svg` is the source of `.claude-plugin/icon.png` |
| `evals/` | `claude plugin eval` cases comparing the plugin against a no-plugin baseline |

## Rules

- **The validator, the `.project` reader, the WinCC archive decoder and the LOGO!Soft Comfort reader use only the Python standard library** and must
  run on Python 3.9 (CI runs 3.9 and 3.12). Optional tools such as `xmllint` or `lxml` are allowed only behind `--xsd`.
- **Every validator rule needs two tests:** an input it must catch and a valid control it must
  accept. A rule tested only on bad input cannot show it is not firing on everything.
- **A reference file over 100 lines has a `## Contents` list** of its sections before the first one
  (a test checks it), so a partial read still shows what is there.
- **Every fact in a reference file is sourced or marked unverified.** Name the manual, standard
  or document number and its version. When a newer product version may differ, tell Claude to
  ask the user rather than assume.
- **The hook must never break a session:** non-PLC files and unreadable events exit 0 (a `.xml`,
  `.sub` or `.st` file counts as PLC only with a marker in its content: `looks_like_plc`), and a
  validator bug exits 1, which Claude Code shows but does not block on. Only real errors exit 2.
- **Bump the version** in both `.claude-plugin/plugin.json` and the root `plugin.json` on every
  change, to the same value (a test checks it); `claude plugin update` does nothing while it is
  unchanged.
- **Test data for the LOGO!Soft Comfort reader is synthetic.** Never commit a downloaded `.lsc`, `.lld` or `.mnp`, bytes copied from one, or names, texts and values taken from one: they are other people's programs, often with a licence that does not allow redistribution. Build streams with the encoders in `tests/lsc_synth.py` and `tests/lsc_circuit_synth.py`, with invented class layouts and values; run real files only through the opt-in `LSC_SAMPLES` tests. A decoded parameter needs an oracle (a printout, screenshot or README beside a public sample) checked by hand; without one it stays `?`.
- Do not bundle vendor schemas or manuals whose licence does not clearly permit redistribution.
- **Test fixtures for the `.project` reader are synthetic.** Never commit a real `.project`,
  or names, text or guids taken from one: it is someone's program.
- **Test fixtures for the WinCC archive decoder are synthetic too.** Never commit real block
  bytes, decoded values, tag names, segment or project names or host names from an archive: it is
  someone's process data. Build blocks with the encoder in the test.
- **Keep descriptions short.** They sit in the context of every session; a test caps their total.
  Say what the skill covers and when to use it, and put the detail in the body.

## Tests

```bash
python3 -m unittest discover -s tests
claude plugin validate .
python3 tools/directory/build.py /tmp/edition && claude plugin validate /tmp/edition --profile directory --strict
claude plugin eval . --trust-plugin --allow-tools Write Edit "Bash(python3 *)" --no-publish
```

Read an eval's `Δ` (with plugin minus without), not its score: a case the baseline already
passes shows nothing about the plugin. After changing a skill's `description`, run the trigger
cases, which check that the right skill still loads (they need no baseline):
`claude plugin eval . --trust-plugin --tag trigger --ablation none --no-publish`. See the README for the macOS eval workaround.

### Mutation tests

Run mutation tests (by hand or with an AI agent) one at a time, each as
`timeout -k 10 300 <cmd>`: an external wrapper, because a timeout inside the runner dies with
it. That is GNU `timeout` (macOS: `brew install coreutils`, then `gtimeout`). Check for
leftover processes at the end: `ps -eo pid,etime,pcpu,command | grep <your scratch path>`.
