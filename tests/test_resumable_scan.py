"""Regression coverage for full-drive recovery and verified folder inventories."""

import errno
import io
import os
import queue
import tempfile
import threading
import unittest

from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import furtag
from furtag import DUPLICATES_FILE, LedgerManager, TagIntegrator
from furtag_settings import Settings, SettingsStore

FULL = OSError(errno.ENOSPC, "synthetic full drive")


class FolderScanFixture(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve() / "media"
        self.root.mkdir()
        self.settings_path = Path(work.name) / "settings.json"
        self.settings = Settings()
        self.settings.output.hydrus_enabled = False
        self.settings.output.sidecars_enabled = True
        self.settings.output.write_folder_json_report = False
        self.settings.pdf.pdf_enabled = False
        for name in furtag.SEARCH_SOURCES:
            setattr(self.settings.sources, f"{name}_enabled", False)

    def engine(self, persisted=False):
        ti = TagIntegrator(settings=self.settings)
        if persisted:
            ti.settings_store = SettingsStore(self.settings_path)
        return ti

    def make_file(self, name, data=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if data is not None else name.encode())
        return path


class TestDiskSpace(FolderScanFixture):
    def test_retry_keeps_both_queues_paused_and_reuses_fetched_results(self):
        ti = self.engine()
        for i in range(4):
            self.make_file(f"img{i}.jpg")

        requests = queue.Queue()
        results = queue.Queue()
        perceptual_started = threading.Event()
        allow_perceptual_return = threading.Event()
        paused_lookup_started = threading.Event()
        calls = Counter()
        writes = []
        disk_full = threading.Event()
        disk_full.set()
        original_write = furtag.atomic_write_bytes

        def hash_lookup(item, _executor):
            calls["hash", item.path.name] += 1
            if item.path.name in ("img0.jpg", "img1.jpg"):
                return set(), set(), [], set()
            if item.path.name == "img2.jpg":
                perceptual_started.wait(5)
            else:
                paused_lookup_started.set()
            return {"creator:hash"}, set(), ["e621"], set()

        def perceptual_lookup(item):
            calls["perceptual", item.path.name] += 1
            if item.path.name == "img0.jpg":
                perceptual_started.set()
                allow_perceptual_return.wait(5)
            else:
                paused_lookup_started.set()
            return {"creator:perceptual"}, set(), ["fluffle"], None

        def write(path, payload):
            writes.append(path.name)
            if path.name == "img2.jpg.txt" and disk_full.is_set():
                raise FULL
            original_write(path, payload)

        cancel = threading.Event()

        def run():
            try:
                results.put(ti.run(
                    self.root, use_terminal_display=False, cancel_event=cancel,
                    on_disk_full=requests.put))
            except BaseException as e:
                results.put(e)

        with patch.object(ti, "hash_tier", side_effect=hash_lookup), patch.object(
                ti, "perceptual_tier", side_effect=perceptual_lookup), patch.object(
                furtag, "atomic_write_bytes", side_effect=write):
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            try:
                first = requests.get(timeout=5)
                self.assertEqual(first.path.name, "img2.jpg.txt")
                self.assertTrue(first.drive)
                allow_perceptual_return.set()
                self.assertFalse(paused_lookup_started.wait(0.15))
                self.assertFalse((self.root / "img0.jpg.txt").exists())
                first.answer(True)
                second = requests.get(timeout=5)
                self.assertEqual(second.path, first.path)
                self.assertFalse(paused_lookup_started.is_set())
                disk_full.clear()
                second.answer(True)
                summary = results.get(timeout=5)
            finally:
                cancel.set()
                allow_perceptual_return.set()
                worker.join(timeout=5)
        if isinstance(summary, BaseException):
            raise summary
        self.assertFalse(summary.cancelled)
        self.assertEqual(summary.tagged, 4)
        self.assertEqual(writes.count("img2.jpg.txt"), 3)
        self.assertEqual(len(calls), 6)
        self.assertTrue(all(count == 1 for count in calls.values()))
        self.assertEqual((self.root / "img0.jpg.txt").read_text(), "creator:perceptual\n")

    def test_end_run_lists_unsaved_output_and_leaves_partial_item_open(self):
        ti = self.engine()
        media = self.make_file("a.jpg")
        original_write = furtag.atomic_write_bytes

        def write(path, payload):
            if path.name == "a.jpg.urls.txt":
                raise FULL
            original_write(path, payload)

        with patch.object(ti, "hash_tier", return_value=(
                {"creator:one"}, {"https://example.test/post"}, ["e621"], set()
        )), patch.object(furtag, "atomic_write_bytes", side_effect=write):
            summary = ti.run(
                self.root, use_terminal_display=False,
                on_disk_full=lambda request: request.answer(False))
        self.assertEqual(summary.stop_reason, "disk_full")
        self.assertTrue(summary.cancelled)
        self.assertEqual(summary.tagged, 0)
        self.assertTrue(any("a.jpg.urls.txt" in item for item in summary.unsaved_outputs))
        self.assertTrue(ti.tag_sidecar_path(media).is_file())
        self.assertFalse(ti.url_sidecar_path(media).exists())
        ledger = LedgerManager().get(self.root)
        self.assertEqual(ledger.records[media.name]["status"], "hashed")
        self.assertIsNone(ledger.dir_manifest)
        self.assertEqual(self.engine().discover(self.root)["items"][0].path, media)

    def test_recovery_marker_fits_when_both_sidecar_names_fit(self):
        media = self.make_file("x" * 239 + ".jpg")
        ti = self.engine()
        self.assertTrue(ti._write_sidecar_results(media, {"tag"}, {"url"}))
        self.assertEqual(ti.tag_sidecar_path(media).read_text(), "tag\n")
        self.assertEqual(ti.url_sidecar_path(media).read_text(), "url\n")

    def test_ending_during_sidecar_write_skips_final_directory_walk(self):
        ti = self.engine()
        self.make_file("a.jpg")
        with patch.object(ti, "hash_tier", return_value=(
                {"tag"}, set(), ["e621"], set()
        )), patch.object(furtag, "atomic_write_bytes", side_effect=FULL), patch.object(
                ti, "finalize_dir_fingerprints") as finalize:
            summary = ti.run(self.root, use_terminal_display=False)
        self.assertEqual(summary.stop_reason, "disk_full")
        finalize.assert_not_called()

    def test_atomic_text_sidecar_preserves_existing_bytes_on_failed_flush(self):
        path = self.make_file("test.txt", b"first\r\nlast")
        ti = self.engine()
        with patch("furtag_settings.os.fsync", side_effect=FULL):
            self.assertIsNone(ti._append_lines(path, {"added", "first"}))
        self.assertEqual(path.read_bytes(), b"first\r\nlast")
        self.assertEqual(sorted(self.root.iterdir()), [path])
        self.assertEqual(ti._append_lines(path, {"added", "first"}), 1)
        self.assertEqual(path.read_bytes(), b"first\r\nlast\nadded\n")

    def test_final_ledger_failure_cannot_announce_completion(self):
        ti = self.engine()
        media = self.make_file("a.jpg")
        original_write = furtag.atomic_write_text

        def write(path, payload):
            if path.name == furtag.LEDGER_FILE and '"matched"' in payload:
                raise FULL
            original_write(path, payload)

        log = io.StringIO()
        with redirect_stdout(log), patch.object(ti, "hash_tier", return_value=(
                {"creator:one"}, set(), ["e621"], set()
        )), patch.object(furtag, "atomic_write_text", side_effect=write):
            summary = ti.run(self.root, use_terminal_display=False)
        self.assertEqual(summary.stop_reason, "disk_full")
        self.assertEqual(summary.tagged, 1)
        self.assertTrue(ti.tag_sidecar_path(media).is_file())
        self.assertEqual(len(summary.unsaved_outputs), 1)
        self.assertIn(furtag.LEDGER_FILE, summary.unsaved_outputs[0])
        self.assertNotIn("DONE", log.getvalue())

    def test_duplicate_report_retries_without_repeating_sidecars_or_lookups(self):
        ti = self.engine()
        self.make_file("a.jpg", b"same")
        duplicate = self.make_file("b.jpg", b"same")
        original_write = furtag.atomic_write_text
        faults = []

        def write(path, payload):
            if path.name == DUPLICATES_FILE and not faults:
                faults.append(path)
                raise FULL
            original_write(path, payload)

        with patch.object(ti, "hash_tier", return_value=(
                {"creator:one"}, set(), ["e621"], set()
        )) as lookup, patch.object(furtag, "atomic_write_text", side_effect=write):
            summary = ti.run(
                self.root, use_terminal_display=False,
                on_disk_full=lambda request: request.answer(True))
        self.assertEqual([self.root / DUPLICATES_FILE], faults)
        self.assertFalse(summary.cancelled)
        self.assertEqual(summary.duplicate_copies_tagged, 1)
        self.assertEqual(lookup.call_count, 1)
        self.assertTrue(ti.tag_sidecar_path(duplicate).is_file())
        self.assertIn("b.jpg", (self.root / DUPLICATES_FILE).read_text())

    def test_cancelling_while_no_dialog_reply_ends_cleanly(self):
        ti = self.engine()
        self.make_file("a.jpg")
        cancel = threading.Event()
        requests = []

        def full(request):
            requests.append(request)
            cancel.set()

        with patch.object(
                furtag, "atomic_write_text", side_effect=FULL):
            summary = ti.run(
                self.root, use_terminal_display=False,
                cancel_event=cancel, on_disk_full=full)
        self.assertEqual(len(requests), 1)
        self.assertEqual(summary.stop_reason, "disk_full")
        self.assertTrue(summary.unsaved_outputs)


class TestInventory(FolderScanFixture):
    def test_preview_reused_only_with_current_files_and_settings(self):
        ti = self.engine()
        media = self.make_file("media.jpg", b"first")
        first = ti.discover(self.root)
        with patch.object(ti, "index", wraps=ti.index) as index:
            self.assertIs(ti.discover(self.root, preview=first), first)
            index.assert_not_called()
            old = media.stat()
            media.write_bytes(b"other")
            os.utime(media, ns=(old.st_atime_ns, old.st_mtime_ns))
            edited = ti.discover(self.root, preview=first)
            self.assertIsNot(edited, first)
            self.assertEqual(index.call_count, 1)
            ti.enabled_e621 = not ti.enabled_e621
            self.assertIsNot(ti.discover(self.root, preview=edited), edited)

    def test_cache_reused_across_integrators_and_rebuilds_only_changed_folder(self):
        self.make_file("first/a.jpg")
        self.make_file("second/b.png")
        self.make_file("second/archive.pdf")
        first = self.engine(persisted=True)
        self.assertEqual(len(first.discover(self.root)["items"]), 2)

        reopened = self.engine(persisted=True)
        with patch.object(
                reopened, "_directory_manifest",
                wraps=reopened._directory_manifest) as manifests, patch.object(
                reopened, "_find_pdfs", side_effect=AssertionError("second walk")):
            warm = reopened.discover(self.root)
            manifests.assert_not_called()
            self.assertIn(self.root / "second/archive", warm["pdf_page_dirs"])
            self.make_file("first/new.png")
            added = reopened.discover(self.root)
            self.assertEqual(manifests.call_count, 1)
            self.assertEqual(len(added["items"]), 3)
            (self.root / "first/new.png").rename(self.root / "first/renamed.png")
            (self.root / "first/a.jpg").unlink()
            changed = reopened.discover(self.root, preview=added)
            self.assertEqual(manifests.call_count, 2)
            self.assertEqual(
                {p.relpath for p in changed["items"]},
                {"first/renamed.png", "second/b.png"})
            reopened.discover(self.root, full_reindex=True)
            self.assertEqual(manifests.call_count, 4)

    def test_same_size_edit_with_restored_mtime_reopens_previously_tagged_media(self):
        ti = self.engine()
        media = self.make_file("a.jpg", b"first")
        with patch.object(ti, "hash_tier", return_value=(
                {"creator:one"}, set(), ["e621"], set()
        )):
            ti.run(self.root, use_terminal_display=False)
        self.assertEqual(self.engine().discover(self.root)["items"], [])
        old = media.stat()
        media.write_bytes(b"other")
        os.utime(media, ns=(old.st_atime_ns, old.st_mtime_ns))
        items = self.engine().discover(self.root)["items"]
        self.assertEqual([item.path for item in items], [media])
        self.assertIsNone(items[0].md5)
