# FurTag

**Point it at a folder. It finds where the art came from and tags it for [Hydrus](https://hydrusnetwork.github.io/hydrus/).**

FurTag reverse-image-searches your media against furry/booru sources (**e621, InkBunny, Danbooru, Gelbooru**, then **Fluffle** / **SauceNAO**), recognises **FurArchiver** exports, then **imports + tags + source URLs + descriptions** into a running Hydrus client — or writes Hydrus-compatible sidecars if you prefer files only.

| | |
| --- | --- |
| **For** | Big personal archives, Hydrus users, furry art libraries |
| **Runs on** | macOS (double-click `.command` / GUI); Python engine is otherwise cross-platform |
| **Needs** | Python 3.10+, API keys for the sites you use, optional Hydrus Client API |
| **Repo** | [github.com/fyne4247/FurTagger](https://github.com/fyne4247/FurTagger) |

Built for large libraries: multi-source MD5 lookups, resumable ledgers, polite rate limits, PDF page rendering, desktop GUI or CLI.

```bash
# GUI
./FurTag.command gui
# legacy GUI-only shortcut: ./FurTag-GUI.command

# CLI
./FurTag.command
```

---

## Features

### Matching

- **Multi-source hash tier** — every file’s local MD5 is looked up on **e621, InkBunny, Danbooru, and Gelbooru** concurrently; results are merged. MD5 identity is byte-exact (no false positives).
- **Perceptual fallback** — images with no hash hit go to **Fluffle**, then **SauceNAO**. Authoritative booru re-queries fill namespaced tags when a post ID is known.
- **Pipelined tiers** — hash and perceptual work run together; a two-track progress display shows each tier’s current file, phase, and ETA.
- **PDF support** — pages render to PNG and enter the perceptual tier. Before rendering, you can set **comic name** and optional **artist** per PDF (`comic:` / `creator:` / `page:`). Choices are saved in `.furtag_pdf.json` beside the pages. Optional if PyMuPDF is installed.
- **Exact-duplicate fan-out** — byte-identical files share one network search; copies get matching ledger records and sidecars.
- **FurArchiver-aware fallback** — a valid `_readme.txt` identifies the archived artist. Files whose names contain that artist receive `creator:<artist>`, `site:furarchiver`, and `site:furaffinity` even when every online search misses. Paired archival HTML becomes a Hydrus note named **furaffinity description**. Both export layouts are supported: HTML beside the media, or `Images/` and sibling `Descriptions/` directories. Exact description text already supplied by another source for the same file is not duplicated.

### Hydrus

- **Client API output** — import files, apply tags, associate URLs (default service: **downloader tags**).
- **Direct source notes** — e621 descriptions, InkBunny titles/descriptions, and FurArchiver HTML descriptions are reused from data FurTag already has, then written straight to Hydrus notes by SHA-256. This is the default and does **not** queue a downloader job per URL.
- **Optional legacy URL enrichment** — exact post URLs can still be queued through Hydrus for parser-only metadata such as timestamps. It is off by default because it is substantially slower. Perceptual/external URLs and multi-file InkBunny submissions remain associate-only.
- **Resumable sidecar sync** — push existing `<file>.txt` / `<file>.urls.txt` into Hydrus without re-searching; successful payloads are checkpointed in the ledger.
- **Configurable live result pages** — New Imports, Newly Tagged, and Duplicate Tagged can update while a scan is running (10-second default cadence) or be created at the end. Each page has its own enabled state, name, and limit; Already Tagged is a separate one-shot pre-scan page.
- **Deleted-file duplicates** — when import hits a previously deleted file, tags/URLs can be applied to current Hydrus duplicate-group members (same URL policy as a normal push). FurTag retains the original SHA and target hashes. A successful empty relationship query is terminal for that Hydrus database; missing permission or API failure remains retryable, and a policy-disabled result reopens if the option is enabled later.
- **Database scan (hash tier)** — scan files already in Hydrus instead of a folder. Hydrus supplies each file's MD5 without transferring a byte, so the four-booru exact-hash fan-out runs unchanged and tags/URLs/notes go straight back onto the file. Selection is a Hydrus query: file domain, `system:number of tags < N`, images only, inbox/archive, free-form predicates, and a `system:limit` cap applied last. Time and consecutive-failure budgets, plus a dry-run mode that writes nothing. Perceptual matching is not part of this mode — run it over a folder for that.
- **Deleted duplicates recovered onto the kept file** — a kept file no booru recognises may share a duplicate group with a deleted file they do. Hydrus keeps the MD5s of files it no longer stores, so those are free extra lookups whose tags belong to the surviving file. Only relationship `8` (duplicate) is followed; alternates are different artwork and are never used. Recovered files appear on the Duplicate Tagged page.
- **Scan bookkeeping as tags** — a database scan marks `furtag:scanned` plus `furtag:matched`/`furtag:nomatch` in a configurable tag service and excludes `-furtag:scanned` next run, so a capped scan walks the database across runs. Files whose lookups errored stay unmarked and are retried. Each run writes a JSONL report and a text summary beside `settings.json`.
- **Database-scoped checkpoints** — Hydrus completion state is bound to a persisted, non-secret database identity plus API origin. FurTag fingerprints the live library from durable local file service keys, so pointing the same API address at a different Hydrus database reopens old Hydrus checkpoints automatically, and switching back restores the previous identity. **Hydrus → Database identity → Reset…** force-revalidates only the currently bound database.
- **Private Hydrus outage queue** — when Hydrus is enabled, ordinary sidecars are off, and an import/tag/URL/note call cannot complete, FurTag stores the completed lookup payload under the media folder's hidden `.furtag-tmp/` directory. The next normal run retries Hydrus without repeating booru or Fluffle calls, then deletes the payload after successful delivery.

### Reports and run stats

- **Folder-scan JSON receipts** — every completed or cancelled folder scan can write a compact JSON report containing totals, image/video counts, source hits, tag counts, duplicates, unmatched files, and pending reviews. Reports live under the platform settings directory (`~/Library/Application Support/FurTag/scans/` on macOS) rather than beside the media. This is on by default and can be disabled under **Settings → Output** without affecting ledgers or retry behavior.
- **Optional GUI stats recap** — after a folder run finishes or is cancelled, the GUI can show tagged images/videos, duplicate copies tagged, individual tag assignments, source totals, top artist/series/character, and five “interesting” tags. The interesting-tag list filters namespaces, anatomy/sex taxonomy, ratings, broad species/body labels, basic poses and expressions, clothing state, file properties (resolution, playtime, animation format), and tags present on almost the whole run. Named garments, settings, and style tags still count. The dialog has its own **Settings → Output** toggle.

### Reliability

- **Session ledger** — `.furtag_ledger.json` per folder, keyed by path + size + nanosecond mtime when available; interrupted runs resume without re-querying finished files.
- **Profile-aware reuse** — matched/no-match decisions are reused only under the same effective source availability and matching settings. Enabling credentials, sources, or a different threshold reopens affected unchanged files while retaining their cached MD5.
- **Transient network errors stay retryable** — source failures are not recorded as clean `nomatch`; partial hash hits wait for every additive source instead of permanently losing metadata.
- **Incomplete output stays retryable** — failed Hydrus tag/URL/note writes and required unmatched imports remain explicit pending checkpoints instead of being recorded as completed output.
- **Permanent failures do not loop** — rejected source credentials disable only that source for the current credential load, deterministic unreadable media is decoder-profile scoped, and transient local I/O/hash failures remain retryable.
- **Safe directory fast-skip** — sealed fingerprints include filenames, nanosecond mtimes, FurTag sidecar state, search profile, output policy, and Hydrus database scope rather than only file count and total bytes.
- **Bounded diagnostics** — informational successes stay out of the issue pane and repeated source failures are summarized instead of producing one warning per file.
- **Atomic PDF completion** — a PDF is considered rendered only when its completion manifest names every finished page; partial renders restart cleanly.
- **Selective safe reset** — NUKE! previews generated files and lets you independently remove ledgers/reports, sidecars, or rendered PDF pages without touching source media.
- **Per-service rate limiting** — independent pacers; SauceNAO adapts to reported quotas and backs off on repeated 429s.
- **Secrets in the OS keyring** (or `FURTAG_*` env vars) — never in `settings.json` or project files.

---

## Requirements

- **Python 3.10+** recommended (3.9+ may work)
- **macOS** for the double-click launchers and Finder drag-and-drop (the Python engine is otherwise cross-platform)
- Packages from `requirements.txt` (installed automatically by the launchers):
  - `pillow>=9.1.0`, `requests`, `certifi`, `regex`
  - `platformdirs`, `keyring`
  - `PySide6` (GUI)
  - `PyMuPDF` (optional PDF support)
- **ImageMagick** (optional, `brew install imagemagick`) — only used to thumbnail
  images too large to decode in process (over 64 megapixels, e.g. long comic
  scans). Without it those files are skipped for perceptual search; everything
  else works unchanged.

---

## Quick start

### GUI

```bash
./FurTag.command gui
# or ./FurTag-GUI.command
# or
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python furtag_gui.py
```

### CLI

```bash
./FurTag.command
# or
.venv/bin/python furtag.py
```

At the start of each pass the CLI asks whether to scan a folder or the Hydrus
database. The database scan is hash-tier only and configures itself
interactively — file domain, tag-count ceiling, file cap, deleted-duplicate
handling, and a dry run — defaulting to whatever the last scan used, so pressing
Enter throughout continues where the previous one stopped.

In the GUI the same choice is the **Scan:** selector at the top of the Scan tab.
Switching to **The Hydrus database** replaces the folder picker with the scan's
options and shows the exact Hydrus query it will run; progress, issues, the run
log, and Cancel are shared with folder scans. The perceptual card is hidden
because this mode does not use it.

The most recently selected folder is restored when the GUI opens, but it is
not indexed automatically. Click **Index** (or choose/drop a different folder)
when you are ready, so opening FurTag cannot immediately walk a large external
volume. **Start** checks the current files and settings before reusing that
preview. FurTag keeps an inventory beside its settings for later launches and
checks for changes before reusing a folder's entries. **Full reindex** rebuilds
the inventory from disk and still honors existing ledgers and sidecars.

If a drive fills during a folder scan, FurTag pauses both lookup queues and
shows the drive and the output it could not save. Free up space and choose
**Retry** to retry that write with the result already fetched. **End run**
stops the scan and lists the unsaved outputs in the Issues panel. The CLI
offers the same choice in an interactive terminal and stops on a full drive
when it cannot ask for input.

Hydrus review pages are configured persistently on the GUI's **Settings →
Hydrus** tab. The CLI uses those saved settings; it no longer asks for a shared
page limit or an Already Tagged override at launch.

On first run the launcher creates `.venv`, installs dependencies, and verifies the HTTPS CA bundle (`certifi`). If you **rename or move** the project folder while a scan is running, restart FurTag so workers pick up the new path.

### Selective reset (NUKE!)

Use **Reset…** in the GUI, or enter `NUKE!` at the CLI folder prompt. After choosing a folder, FurTag previews its generated files and lets you select any combination of:

- ledgers and reports (`.furtag_ledger.json`, `duplicates.log`, and temporary versions)
- FurTag tag/URL sidecars
- rendered PDF page PNGs

Ledgers/reports and sidecars are selected by default; rendered PDF pages are not. Each category is independent, so you can remove only the ledger/report state, only sidecars, or only rendered pages. FurTag requires confirmation, refuses filesystem roots, and never deletes source media or source PDFs.

---

## Credentials

Open **Credentials** in the GUI, or set environment variables:

| Field | Environment variable |
| ----- | -------------------- |
| e621 username / API key | `FURTAG_E621_USERNAME` / `FURTAG_E621_API_KEY` |
| InkBunny username / password | `FURTAG_INKBUNNY_USERNAME` / `FURTAG_INKBUNNY_PASSWORD` |
| Danbooru username / API key | `FURTAG_DANBOORU_USERNAME` / `FURTAG_DANBOORU_API_KEY` |
| Gelbooru user id / API key | `FURTAG_GELBOORU_USER_ID` / `FURTAG_GELBOORU_API_KEY` |
| SauceNAO API key | `FURTAG_SAUCE_NAO_API_KEY` |
| Hydrus API URL / access key | `FURTAG_HYDRUS_API_URL` / `FURTAG_HYDRUS_ACCESS_KEY` |

Resolution order: **environment → OS keyring**. Missing credentials disable only that source.
Setting `FURTAG_DISABLE_KEYRING=1` drops the keyring step entirely — see
[macOS: keychain prompts](#macos-python-wants-to-use-your-confidential-information)
below.

All fields live in a single keyring item (`org.furtag.FurTag` / `credentials_v1`).
Older builds used one item per field; FurTag folds those into the single item on
first launch, which on macOS costs one burst of authorization prompts and then
stops asking.

### macOS: "Python wants to use your confidential information…"

If that prompt returns no matter how often you click **Always Allow**, the app
is running under an ad-hoc-signed Python (Homebrew's, when launched via
`./FurTag.command`). macOS pins the grant to that binary's exact code hash, so
every `brew upgrade python@3.14` silently revokes it. Two ways out:

- **Turn the keyring off and use a local `.env` file** (simplest; works today):

  ```bash
  cp .env.example .env      # already gitignored
  chmod 600 .env
  ```

  Keep `FURTAG_DISABLE_KEYRING=1` in it. `FurTag.command` sources `.env` before
  launching, so FurTag never touches the keychain and never prompts. The GUI
  **Credentials** dialog reads and writes this file, so you still fill it in
  through the UI — hand-editing is optional. Set `FURTAG_ENV_FILE` to put the
  file somewhere other than the project directory.

  The trade: credentials sit in plaintext, readable by your user account. That
  is fine on a personal machine and wrong on a shared one.

- **Build and run the signed `FurTag.app`** — see `packaging/README.md`
  ("macOS — local use"). Keeps secrets in the keychain and still stops the
  prompts, because a stable signature is something macOS can remember. A free
  self-signed certificate is enough.

Non-secret options (thresholds, source toggles, page configuration, sidecar patterns, rate limits, direct notes, optional URL enrichment, run stats/reports, and Hydrus database identity) live in platform-specific `settings.json` via `platformdirs`.

Each Hydrus review page has its own toggle, name, and limit (`0` means
unlimited). For the three scan-result pages:

- **Live** lazily creates the page when its first results arrive, then appends
  later batches at the configured 0–60 second cadence. A finite limit keeps the
  **first N** results.
- **End of run** creates the page only during finalization. A finite limit keeps
  the **newest N** results.

Already Tagged is built once before matching from unchanged ledger records and
uses only its own toggle and limit. Hydrus's Client API can append files to an
open page but cannot remove individual files, so an exact live rolling newest-N
page is not possible. FurTag therefore states the finite live behavior as
first-N and does not create rollover pages or temporary database tags. The
metadata-downloader page is owned by Hydrus's downloader and is configured
separately from these review-page limits.

The GUI also remembers up to 12 recently selected scan folders there, including temporarily disconnected volumes; the **Clear** button forgets the list. This history is local machine state: it is never written into the repository, media ledgers, or sidecars, and local settings/state filenames are gitignored.

**InkBunny:** enable API access and adult ratings in account settings.  
**Danbooru:** verified-email account for auth; FurTag falls back to anonymous MD5 lookup if the key is rejected.  
**Hydrus Client API:** enable under *services → manage services*; access key needs import files, edit tags, edit URLs, **Add Notes / Edit File Notes**, and manage pages. Add **Search for and Fetch Files** for MD5→SHA-256 caching / sidecar resume. Add **Manage File Relationships** for deleted-duplicate tagging. URL classes/parsers are needed only if you enable the optional slow URL-enrichment path.

---

## Security

- Secrets belong in the keyring or environment — **not** in the repo, logs, or progress events.
- There is no end-user `credentials.txt` import path.
- Local signing materials (if any) go under `certs/` (gitignored); see `certs/README.md` and `packaging/README.md`.

---

## How it works

1. **Index** — walk the tree; skip unchanged ledger entries, existing tag sidecars (when configured), and junk files.
2. **Hash** — MD5 (and optional Hydrus SHA-256 cache) in a thread pool.
3. **Hash tier** — e621 / InkBunny / Danbooru / Gelbooru by MD5, concurrent.
4. **Perceptual tier** — Fluffle → SauceNAO for images that missed every hash lookup.
5. **Local archive enrichment** — when an enclosing FurArchiver `_readme.txt` is present, merge its filename-qualified artist/site tags and paired HTML description. This supplements a web match or becomes the fallback when no web source matches.
6. **Write** — Hydrus push and/or sidecars; source descriptions go directly to Hydrus notes. Exact URLs may optionally enter the legacy downloader-enrichment path.

FurArchiver's HTML `<img src>` is a relative FurArchiver asset path such as
`/artist/filename.ext`; it is not a Fur Affinity submission page and does not
contain the original FA `/view/<id>` value. FurTag therefore does not associate
it as a Fur Affinity source URL.

**URL write policy**

| Source of URLs | Hydrus behavior |
| -------------- | ---------------- |
| MD5 hash-tier post URLs (e621 / single-file IB / Danbooru / Gelbooru) | Associated normally; may also be queued for optional legacy enrichment |
| Multi-file InkBunny submission pages (`/s/{id}` with pagecount > 1) | Associated only (never queued for download) |
| Perceptual / external / artist “source” links | Associated only |

**Ledger statuses** include `matched`, `nomatch`, `duplicate`, `pending_review`, `unreadable`, and `hashed` (retry later). Hydrus import/metadata disposition, unmatched-import completion, FurArchiver metadata version, and sidecar reconciliation are stored as independent checkpoints. If lookup succeeded but Hydrus failed, the row remains retryable and the next normal launch restores the payload from a normal sidecar or the private `.furtag-tmp/<media>.hydrus.json` queue before source searching. The temporary payload is removed after successful delivery, so the manual whole-folder sidecar-sync option is not needed for this recovery. Legacy top-level `hydrus_deleted` rows remain readable but are revalidated once if they lack the current Hydrus database scope.

The metadata ledger version was bumped for direct notes. Once Hydrus has note-editing permission, the next scan intentionally revisits older e621/Inkbunny matches once, reusing cached MD5s. Old rows that lack a search profile or scoped Hydrus checkpoint may also be revalidated once after this upgrade; cached MD5s avoid repeating the disk-heavy hash pass. If Hydrus is offline, notes are disabled, or the key lacks permission, note backfill is deferred without repeatedly querying sources.

For a large existing library whose legacy matches were already written to the same Hydrus database, the optional migration tool avoids re-searching trustworthy historical matches. Hydrus must be running and the API key must have **Search for and Fetch Files** permission. It is read-only unless `--apply` is supplied:

```bash
.venv/bin/python tools/migrate_legacy_ledgers.py "/path/to/library"
.venv/bin/python tools/migrate_legacy_ledgers.py "/path/to/library" --apply
```

The tool upgrades only unchanged matched rows whose hash is confirmed as a current local Hydrus file. Before applying, it copies every affected ledger into a hidden timestamped backup beneath the library root, invalidates old directory seals, and leaves missing, changed, deleted, or otherwise unverifiable rows for the normal scanner.

---

## Output (sidecars)

When sidecars are enabled:

| File | Contents |
| ---- | -------- |
| `<file>.<ext>.txt` | tags, one per line |
| `<file>.<ext>.urls.txt` | source URLs, one per line |
| `<file>.<ext>.json` | tags and URLs together when JSON sidecars are selected |

Namespaces follow Hydrus conventions (`creator:`, `character:`, `species:`, `series:`, `comic:`, `page:`, `site:`, …).

---

## Project layout

| Path | Role |
| ---- | ---- |
| `furtag.py` | Engine orchestration, sources, scanning |
| `furtag_hydrus.py` | Hydrus Client API sink + URL routing |
| `furtag_urls.py` | URL write policy (associate vs enrich) |
| `furtag_gui.py` | PySide6 desktop app |
| `furtag_settings.py` / `furtag_credentials.py` | Preferences + secrets |
| `furtag_events.py` / `furtag_review.py` | Progress events + Fluffle review queue |
| `tests/` | Unit tests (`python -m unittest discover -s tests`) |
| `packaging/` | PyInstaller / signing notes |

---

## Packaging

See `packaging/README.md`. Build natively per OS; **sign** macOS/Windows builds before testing keyring persistence across upgrades.

A Homebrew cask skeleton lives in `packaging/homebrew/` — it is **not** ready to publish until you have a signed, notarized `.app` zip on a GitHub Release (see packaging notes). Until then, clone + `./FurTag-GUI.command` is the supported install path.

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

---

## License

MIT — see [LICENSE](LICENSE).
