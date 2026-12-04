"""Filesystem evidence and disposable saved manifests for folder discovery."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from furtag_settings import atomic_write_text

CACHE_VERSION = 2


def file_version(info: os.stat_result) -> tuple[int, int, int]:
    return info.st_dev, info.st_ino, info.st_ctime_ns


@dataclass
class DirectoryListing:
    names: set[str]
    media: dict[str, os.stat_result]
    signature: str
    verifiable: bool


@dataclass
class FolderInventory:
    directories: dict[Path, DirectoryListing] = field(default_factory=dict)
    pdfs: list[Path] = field(default_factory=list)
    verifiable: bool = True

    def signatures(self) -> dict[Path, str]:
        return {path: listing.signature for path, listing in self.directories.items()}


def inventory_tree(
    root: Path,
    media_kind: Callable[[str], str | None],
    pdf_extensions: set[str],
    should_cancel: Callable[[], bool],
    on_progress: Callable[[int, int, Path], None],
) -> FolderInventory:
    """Read each directory once and recheck file metadata even on cache hits."""
    inventory = FolderInventory()
    pending = [root]
    found_media = 0
    while pending and not should_cancel():
        directory = pending.pop()
        children: list[str] = []
        names: set[str] = set()
        media: dict[str, os.stat_result] = {}
        evidence = []
        verifiable = True
        try:
            with os.scandir(directory) as entries:
                for entry in sorted(entries, key=lambda entry: entry.name):
                    name = entry.name
                    if name.startswith(".") and name.endswith(".tmp"):
                        continue
                    names.add(name)
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if not name.startswith("."):
                                children.append(name)
                            elif name == ".furtag-tmp":
                                # Private staging files affect search completion.
                                # Verify live rather than cache a directory that
                                # contains independent pending outputs.
                                with os.scandir(entry.path) as staged:
                                    if any(staged):
                                        verifiable = False
                            evidence.append((name, "directory"))
                            continue

                        info = entry.stat()
                        if entry.is_symlink():
                            # The target may live outside this inventory, including
                            # under an unwalked symlink to a description folder.
                            verifiable = False
                        if not info.st_ino or not info.st_ctime_ns:
                            verifiable = False
                        evidence.append((name, info.st_mode, info.st_size,
                                         info.st_mtime_ns, file_version(info)))
                    except OSError:
                        # Missing or unavailable evidence cannot validate a cache.
                        verifiable = False
                        continue
                    if name.startswith(".") or stat.S_ISDIR(info.st_mode):
                        continue
                    if media_kind(name):
                        media[name] = info
                    elif os.path.splitext(name)[1].lower() in pdf_extensions:
                        inventory.pdfs.append(directory / name)
        except OSError:
            verifiable = False
        signature = hashlib.sha256(repr(evidence).encode("utf-8")).hexdigest()
        inventory.directories[directory] = DirectoryListing(
            names, media, signature, verifiable)
        inventory.verifiable = inventory.verifiable and verifiable
        pending.extend(directory / name for name in reversed(children))
        found_media += len(media)
        if len(inventory.directories) % 25 == 0:
            on_progress(len(inventory.directories), found_media, directory)
    if pending:
        inventory.verifiable = False
    return inventory


@dataclass
class DirectoryIndex:
    pending: list[str] = field(default_factory=list)
    tagged: int = 0
    checked: int = 0
    sealed: bool = False


class InventoryCache:
    """One cache for each selected root, stored with the app's local data."""

    def __init__(self, directory: Path | None, root: Path, *, bypass: bool) -> None:
        digest = hashlib.sha256(os.fsencode(root)).hexdigest()
        self.path = directory / f"{digest}.json" if directory is not None else None
        self.entries: dict[str, list] = {}
        self.updated: dict[str, list] = {}
        if self.path is not None and not bypass:
            try:
                payload = json.loads(self.path.read_text("utf-8"))
                if payload.get("version") == CACHE_VERSION:
                    self.entries = payload["directories"]
                    if not isinstance(self.entries, dict):
                        self.entries = {}
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                pass

    def reuse(self, relative: str, listing: DirectoryListing,
              policy: str) -> DirectoryIndex | None:
        cached = self.entries.get(relative)
        if (not isinstance(cached, list) or len(cached) != 6
                or cached[:2] != [listing.signature, policy]):
            return None
        pending, tagged, checked, sealed = cached[2:]
        if (not isinstance(pending, list)
                or any(not isinstance(name, str) or name not in listing.media
                       for name in pending)
                or type(tagged) is not int or type(checked) is not int
                or type(sealed) is not bool
                or tagged < 0 or checked < 0
                or tagged + checked + len(pending) != len(listing.media)
                or (sealed and pending)):
            return None
        if len(set(pending)) != len(pending):
            return None
        self.updated[relative] = cached
        return DirectoryIndex(pending, tagged, checked, sealed)

    def remember(self, relative: str, signature: str, policy: str,
                 result: DirectoryIndex) -> None:
        self.updated[relative] = [
            signature, policy, result.pending, result.tagged, result.checked,
            result.sealed,
        ]

    def save(self) -> None:
        if self.path is None or self.updated == self.entries:
            return
        try:
            atomic_write_text(self.path, json.dumps({
                "version": CACHE_VERSION, "directories": self.updated,
            }, ensure_ascii=True, separators=(",", ":")))
        except OSError:
            # An optional acceleration cannot prevent scanning the library.
            pass
