# Changelog

All notable changes to FurTag are documented here.

## Unreleased

- **e621 matches work again** — FurTag reads both current and older search and single-post responses. It requests grouped tags so artists, characters, and species keep their categories. Unexpected post formats stay available for retry.
- **Clearer connection warnings** — A failed Hydrus connection no longer triggers a misleading warning about deleted duplicates. InkBunny login timeouts now explain how to retry and which sources can continue.
- **Elapsed time is a clock** — GUI progress cards showed raw seconds (`elapsed 83s`). They now show `elapsed 00:01:23`, and the terminal progress clock uses the same zero-padded HH:MM:SS form for elapsed time and ETA.
- **Interesting tags skip generic ones** — the end-of-run recap compared underscore names with tags that are stored with spaces, so `hi res` and `open mouth` (and anything else already on the skip list) still led the list. Matching now uses that stored form. Anatomy, gender, and clothing state are matched by word, so `genitals`, `penile`, and compounds drop together, while a named garment still counts. Resolution, playtime, animation format, year, and "has text" tags are treated as file notes. A tag that covers almost the whole run is still hidden.
- **Hydrus database scan (hash tier)** — a new scan mode that works on files already in Hydrus instead of a folder on disk. Hydrus supplies each file's MD5 without transferring a byte, so the existing four-booru exact-hash fan-out runs unchanged and writes tags, source URLs, and notes straight back onto the file. Selection is a Hydrus query — file domain, `system:number of tags < N`, images only, inbox/archive, free-form predicates, and a `system:limit` cap applied last so the budget is spent on files that passed every filter. Budgets for wall-clock time and consecutive failures, plus a dry-run mode that writes nothing. Perceptual matching is deliberately not part of this mode.
- **Deleted duplicates are looked up for the file you kept** — a kept file no booru recognises often shares a duplicate group with a deleted file they do. Hydrus keeps the MD5s of files it no longer stores, so those hashes are free extra lookups whose results belong to the surviving file. Only relationship `8` (duplicate) is followed — alternates are deliberately different artwork, so their tags would be wrong. Members still present are excluded, and recovered files land on the Duplicate Tagged page. Off-by-default for files that already matched; configurable to always.
- **Scan source selector in the GUI** — the Scan tab now chooses between a folder and the Hydrus database; picking the database swaps the folder picker for the scan's selection, duplicate, bookkeeping, and budget options, with a live preview of the exact Hydrus query. Progress, issues, log, and Cancel are shared with folder scans; the perceptual card and the folder-only actions are hidden because this mode has no use for them. Starting an uncapped, non-dry run asks for confirmation first.
- **Scan bookkeeping lives in Hydrus, not a ledger** — a database scan marks each file `furtag:scanned` plus `furtag:matched`/`furtag:nomatch` in a configurable tag service, and puts `-furtag:scanned` in the next run's query. That makes a capped scan walk the database across runs instead of re-examining its first N files, and unlike a ledger it is visible, searchable, and undoable from inside Hydrus. A file whose lookup errored is left unmarked so the next run retries it, mirroring how the folder pipeline refuses to seal a partial hit. Each run also writes a JSONL report plus a text summary beside `settings.json`.
- **Credentials no longer leak into the log** — `requests` puts the whole request URL in its exception text, so a Gelbooru or SauceNAO failure printed the live API key verbatim into the issue pane, and into any screenshot of it. `notify()` — the single point every user-facing message passes through — now masks every known secret value, so a new source cannot forget to. `redact_secrets()` already existed and was tested, but nothing had ever called it. **Rotate any Gelbooru or SauceNAO key that has appeared in a FurTag log.**
- **A dropped Gelbooru connection retries instead of costing the lookup** — Gelbooru closes TLS connections mid-handshake often enough under the concurrent hash tier that a lone `SSLEOFError` says nothing about the file; the same MD5 usually succeeds on the next attempt. Transport failures now get a second attempt, paced by the existing lane pacer. Only transport failures: a response the server actually sent is a real answer and is raised as it stands. When both attempts fail the lane pauses 10s, for the same reason Fluffle's 5xx path backs off, and the file stays retryable.
- **Indexing does ~86% fewer syscalls** — `has_sidecar`, `_directory_manifest`, and `local_path_complete` now answer "does this sidecar exist?" from the directory listing the walk already read, instead of stat-ing each of the six candidate names per media file. Measured on a 155,092-file library on an external USB volume: 1,085,970 stat calls to 155,418, and 143.0s to 126.9s warm. The manifest digest is unchanged bit-for-bit, so existing directory seals stay valid. Per-directory recomputation of the search-profile, output-policy, and direct-notes digests was also hoisted out of the walk. The remaining cost is `os.walk` itself (~57s of that 127s), which this does not address.
- **Indexing reports progress** — a long index showed a static "Indexing…" in the GUI, indistinguishable from a hang. It now reports folders scanned and media found as it goes, through the same observer the scan uses.
- **Launch is no longer blocked by the last folder** — FurTag restores the most recently scanned folder on startup but no longer indexes it immediately. Indexing disables Browse, the drop target, Recent, Reset, and the whole Settings panel, so on a large library the window arrived unusable and stayed that way until discovery finished. The restored folder now waits behind a new **Index** button beside Browse; picking a folder yourself (Browse, drop, or Recent) still indexes right away, since that is an explicit choice.
- **Huge pages are thumbnailed, not skipped** — sources past the 64 MP in-process ceiling (long comic scans, 300 MP+ pages) are now downscaled out of process by ImageMagick, which streams the file instead of decoding it whole. Pillow's own decompression-bomb guard is disabled in favour of FurTag's ceiling check, so these files no longer raise a retryable error on every scan forever. Without ImageMagick installed they become an honest permanent skip with an install hint shown only when a huge page needs it; transient ImageMagick execution failures remain retryable. Decoder profile bumped to v2 so previously sealed rows are re-examined.
- **Fluffle 5xx backoff** — a Fluffle server error now pauses the Fluffle lane for 15 seconds instead of letting the rest of the queue fail through at full rate. The file stays retryable.
- **Zero-byte files named honestly** — a 0-byte file is reported as empty before the Hydrus import attempt, instead of surfacing as an opaque `status=4` import failure.
- **Selective Hydrus failure recovery** — when a lookup succeeds and sidecars are safely written but the Hydrus import/metadata request fails, FurTag now records a resolved match with a pending Hydrus checkpoint. The next normal launch retries only those paths from their sidecars before searching, preserving direct-note/routing context without running the costly whole-folder sidecar sync or querying source sites again. Pre-upgrade `hashed` rows that already have FurTag sidecars are adopted by the same targeted pass.
- **Live Hydrus review pages restored** — New Imports, Newly Tagged, and Duplicate Tagged now publish through a background page worker at a configurable 0–60 second cadence (10 seconds by default), creating each page lazily and appending in batches without holding up matching workers. Completion and cancellation synchronously drain queued results.
- **Honest per-page controls** — all four review pages now have independent enabled states, names, and limits. Scan-result pages choose Live (finite limits keep the first N) or End of run (finite limits keep the newest N); Already Tagged remains a one-shot pre-scan page. The old global limit and GUI/CLI session overrides are removed. Hydrus cannot remove individual files from an open page, so FurTag does not claim live rolling newest-N behavior and does not use rollover pages or temporary tags.
- **Isolated page failures** — closing a live page or failing one Manage Pages request disables only that page for the current scan, produces one aggregated warning, and does not affect tagging or other review pages. Page keys and queued hashes are reset between scans.
- **Quieter deleted-duplicate tagging** — successful propagation to current duplicate-group members is now aggregated like the existing no-current-duplicates notice instead of printing one line for every deleted source file.
- **No-match queue reconciliation** — prior no-match files completed by the Hydrus pre-scan pass are now removed from the already-built search queue, preventing an immediate redundant booru/perceptual rescan in the same run. The summary reports live, previously deleted, vetoed, terminal, and still-pending outcomes accurately instead of calling every result a new import.
- **Legacy match migration** — `tools/migrate_legacy_ledgers.py` can conservatively bind unchanged legacy matches to the current search profile and Hydrus database. It defaults to dry-run, verifies each SHA-256 (or MD5-resolved SHA-256) is currently local in Hydrus, backs up every changed ledger, and leaves unverifiable rows open.
- **Quieter cancellation/deleted-file logging** — expected lookup cancellation no longer appears as a source failure, and repeated “previously deleted; no current duplicates” notices are informational and aggregated instead of flooding the issue stream one file at a time.
- **Typed Hydrus outcomes** — imports now preserve separate import and metadata states, including live, previously deleted, vetoed, permission-missing, policy-skipped, and retryable failures. Deleted originals retain their SHA-256 and any successfully tagged duplicate targets.
- **Correct deleted-file completion** — only a successful empty relationship query creates a terminal no-duplicate result. Missing relationship permission and relationship/API failures remain retryable; disabling duplicate tagging is terminal only for that policy and reopens when enabled.
- **Hydrus database scoping** — normal output, unmatched imports, sidecar sync, and directory seals are bound to a persisted non-secret Hydrus profile UUID plus normalized API origin. The GUI has an explicit action for replacing/rebuilding a Hydrus database.
- **Search-profile invalidation** — source toggles, credential availability/auth mode, perceptual thresholds, and matching policy now participate in ledger and directory reuse decisions. Newly available sources reopen old matches/no-matches without discarding reusable MD5s.
- **Output-completeness fixes** — a sidecar can satisfy its own sink but no longer hides stale search state, unresolved hashes, failed Hydrus writes, or a newly required unmatched import. Directory seals include current sidecar/output policy and cannot reseal cancelled or incomplete recovery work.
- **Resumable unmatched imports** — no-match search truth and Hydrus import completion are independent checkpoints. Status-3 and veto outcomes retain their SHA/reason, while failed required imports remain queued for reconciliation.
- **Duplicate correctness** — prior clean no-match and scoped deleted outcomes resolve new exact copies without redundant searches/imports. Mirrored historical matches preserve known tag time and metadata version instead of inventing current freshness.
- **Sidecar-sync hardening** — candidates stream in bounded batches, hidden directories follow main-scan traversal rules, terminal deleted outcomes are checkpointed separately from failures, and legacy unscoped checkpoints cannot cross Hydrus databases.
- **Fingerprint and decoder hardening** — nanosecond mtimes now flow through normal scans, duplicate/review rows, and sidecar sync; decoder-profile changes reopen deterministic unreadable rows, while transient image and local-hash I/O failures remain retryable. Pillow is explicitly constrained to `>=9.1.0` with a compatibility fallback.
- **Cleaner diagnostics** — success messages no longer pollute the issue pane, relationship-permission warnings are session-bounded, and repeated per-source failures are aggregated with a final count.
- **Direct source notes** — e621 descriptions and InkBunny titles/descriptions now go straight from their existing API responses to Hydrus `/add_notes/set_notes`; the slow URL-downloader enrichment path is now optional and off by default.
- **Persistent recent folders** — the GUI remembers a bounded MRU list in the platform-specific user settings file, including temporarily disconnected volumes.
- **Safer retries** — transient source failures, partial additive hash hits, exhausted SauceNAO quota, and incomplete Hydrus/sidecar writes no longer become permanent `nomatch`/`matched` ledger records; permanent credential/media failures no longer loop forever.
- **Ledger backfill + manifests** — old resolved entries retry once for direct notes, and directory fast-skip fingerprints now cover names, nanosecond mtimes, and sidecar state.
- **Capability-aware backfill** — sidecar/offline scans defer direct-note migration until Hydrus can actually write notes, while missing optional permissions no longer cause full-library retry loops.
- **Duplicate completion safety** — exact copies remain pending until the canonical result and each per-copy sidecar write complete successfully.
- **PDF resume correctness** — partial page folders no longer count as completed renders; an atomic completion manifest validates every page.
- **Live credential safety** — reloading/removing credentials clears stale source sessions and Hydrus permissions before reconnecting.
- **GUI lifecycle hardening** — stale discovery results cannot populate a newly selected folder, indexing workers are retained safely, and scan-folder controls lock during active work.
- **Privacy hardening** — local settings, recent paths, Codex memory, and FurTag PDF runtime metadata are explicitly gitignored.

### Upgrade note

The first scan after this upgrade may revalidate legacy rows and directory seals that lack a current search profile, output policy, or Hydrus database scope. Existing MD5 checkpoints are retained, so this should avoid repeating the disk-heavy hash pass even when network/output reconciliation is required.

## [0.1.0] — 2026-07-26

First public snapshot of the current `main` tree. Suitable for people who already run Hydrus and want automated booru-backed tagging.

### Highlights

- **Multi-source hash tier** — concurrent MD5 lookup on e621, InkBunny, Danbooru, and Gelbooru; results merged.
- **Perceptual fallback** — Fluffle → SauceNAO when hash misses; optional Fluffle review queue.
- **Hydrus Client API sink** — import, tags, URL association, result pages, deleted-file duplicate tagging, resumable sidecar sync.
- **Exact-URL metadata enrichment** — byte-exact post URLs can be queued through Hydrus downloaders for notes/descriptions (toggleable).
- **PDF comics** — render pages to PNG; before render, set **comic name** and optional **artist** (`comic:` / `creator:` / `page:`), stored in `.furtag_pdf.json`.
- **Desktop GUI + CLI** — PySide6 app and double-clickable macOS launchers; secrets in OS keyring or `FURTAG_*` env vars.
- **Resumable ledgers** — per-folder `.furtag_ledger.json` so interrupted runs pick up cleanly.

### Recent fixes (leading into 0.1.0)

- **Multi-file InkBunny** — submission URLs with more than one file are **associated only**, not queued for Hydrus download (avoids importing every page of a multi-file post).
- **InkBunny noise** — filter ubiquitous `keywording policy` keywords as junk tags.
- **GUI status lights** — source indicators are green when active, red when off/unavailable (so they stop looking like radio buttons).

### Install (this release)

No signed binary yet. Clone the repo and run:

```bash
./FurTag-GUI.command
# or
./FurTag.command
```

See the README for credentials, Hydrus API permissions, and source setup.

### Not in this release

- Notarized macOS `.app` / Homebrew cask (skeleton only under `packaging/homebrew/`)
- Windows/Linux first-class installers
