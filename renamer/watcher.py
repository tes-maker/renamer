"""Recursive folder watching with inotify, integrated into the GLib loop."""
import ctypes
import os
import struct

from gi.repository import GLib

from .i18n import tr
from .naming import dir_is_excluded, is_temporary

CLOSE_WRITE, MOVED_FROM, MOVED_TO, CREATE = 0x8, 0x40, 0x80, 0x100
Q_OVERFLOW, IGNORED, ISDIR = 0x4000, 0x8000, 0x40000000
ONLYDIR, DONT_FOLLOW = 0x01000000, 0x02000000
MASK = CLOSE_WRITE | MOVED_FROM | MOVED_TO | CREATE | ONLYDIR | DONT_FOLLOW

_libc = ctypes.CDLL(None, use_errno=True)


class Watcher:
    """on_saved(path): file written or arrived; on_moved(old, new): renamed by hand."""

    def __init__(self, on_saved, on_moved):
        self.on_saved, self.on_moved = on_saved, on_moved
        self.fd = -1
        self.source = 0
        self.roots = []
        self.paths = {}      # wd -> folder
        self.moves = {}      # cookie -> old path
        self.error = None

    def start(self, roots):
        self.stop()
        self.error = None
        self.fd = _libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            self.error = os.strerror(ctypes.get_errno())
            return
        self.roots = [os.path.realpath(r) for r in roots if os.path.isdir(r)]
        for root in self.roots:
            self._add_tree(root)
        self.source = GLib.io_add_watch(self.fd, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self._read)

    def stop(self):
        if self.source:
            GLib.source_remove(self.source)
        if self.fd >= 0:
            os.close(self.fd)
        self.fd, self.source = -1, 0
        self.paths.clear()
        self.moves.clear()

    def root_of(self, path):
        matches = [r for r in self.roots if path.startswith(r.rstrip("/") + "/")]
        return max(matches, key=len) if matches else None

    def _add_tree(self, top, report=False):
        for folder, dirs, files in os.walk(top):
            if folder not in self.roots and dir_is_excluded(folder):
                dirs.clear()
                continue
            wd = _libc.inotify_add_watch(self.fd, os.fsencode(folder), MASK)
            if wd >= 0:
                self.paths[wd] = folder
            elif ctypes.get_errno() == 28:  # ENOSPC: watch limit reached
                self.error = tr("Too many folders to watch (fs.inotify.max_user_watches)")
                print(self.error, flush=True)
                return
            if report:
                # Files created before the watch on their folder was in place.
                for name in os.listdir(folder) if wd >= 0 else files:
                    full = os.path.join(folder, name)
                    if os.path.isfile(full):
                        self.on_saved(full)

    def _remove_tree(self, top):
        for wd, folder in list(self.paths.items()):
            if folder == top or folder.startswith(top + "/"):
                _libc.inotify_rm_watch(self.fd, wd)
                del self.paths[wd]

    def _read(self, *_):
        try:
            data = os.read(self.fd, 1 << 18)
        except BlockingIOError:
            return True
        pos = 0
        while pos < len(data):
            wd, mask, cookie, size = struct.unpack_from("iIII", data, pos)
            name = os.fsdecode(data[pos + 16:pos + 16 + size].rstrip(b"\0"))
            pos += 16 + size
            self._event(wd, mask, cookie, name)
        return True

    def _event(self, wd, mask, cookie, name):
        if mask & Q_OVERFLOW:
            for root in self.roots:
                self._add_tree(root)
            return
        if mask & IGNORED:
            self.paths.pop(wd, None)
            return
        folder = self.paths.get(wd)
        if folder is None or not name:
            return
        path = os.path.join(folder, name)
        if mask & ISDIR:
            if mask & MOVED_FROM:
                self._remove_tree(path)
            elif mask & CREATE:
                self._add_tree(path, report=True)
            elif mask & MOVED_TO:
                self._add_tree(path)
        elif mask & CLOSE_WRITE:
            self.on_saved(path)
        elif mask & MOVED_FROM:
            if len(self.moves) > 1000:
                self.moves.clear()
            self.moves[cookie] = path
        elif mask & MOVED_TO:
            old = self.moves.pop(cookie, None)
            # Coming from a temporary file (browser, LibreOffice…), this is a save.
            if old is None or is_temporary(os.path.basename(old)):
                self.on_saved(path)
            else:
                self.on_moved(old, path)
