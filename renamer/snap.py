"""What works differently inside a snap: session start, notifications and folders."""
import os
from pathlib import Path

from gi.repository import Gio, GLib

SNAP = os.environ.get("SNAP_NAME") == "save-renamer"

AUTOSTART = """[Desktop Entry]
Type=Application
Name=Renamer
Exec=save-renamer --gapplication-service
"""


def enable_autostart():
    """snapd starts the application at login if this file exists (see "autostart" in snapcraft.yaml)."""
    path = Path(os.environ["SNAP_USER_DATA"]) / ".config/autostart/save-renamer.desktop"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(AUTOSTART, encoding="utf-8")


def real_home():
    """In a snap, $HOME is a private folder."""
    return os.environ.get("SNAP_REAL_HOME") or str(Path.home())


def real_path(path):
    """The file chooser may return a portal path: find the actual folder behind it."""
    try:
        return os.getxattr(path, "user.document-portal.host-path").rstrip(b"\0").decode()
    except (OSError, UnicodeDecodeError):
        return path


class Notifier:
    """Direct org.freedesktop.Notifications client.

    GNotification goes through D-Bus activation of the application's desktop file,
    whose name is changed by snapd: its buttons would do nothing.
    """
    NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"

    def __init__(self, on_action):
        self.on_action = on_action      # (action, target, activation token)
        self.shown = {}                 # our id -> (server id, {key: (action, target)})
        self.tokens = {}
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.bus.signal_subscribe(self.NAME, self.NAME, None, self.PATH, None,
                                  Gio.DBusSignalFlags.NONE, self._signal)

    def _call(self, method, args, reply=None):
        return self.bus.call_sync(self.NAME, self.PATH, self.NAME, method, args, reply,
                                  Gio.DBusCallFlags.NONE, 5000)

    def send(self, ident, title, body, default, buttons):
        actions, handlers = [], {}
        for i, (label, action, target) in enumerate(buttons):
            actions += [str(i), label]
            handlers[str(i)] = (action, target)
        if default:
            actions += ["default", ""]
            handlers["default"] = default
        replaces = self.shown[ident][0] if ident in self.shown else 0
        hints = {"desktop-entry": GLib.Variant("s", "save-renamer_save-renamer")}
        try:
            number, = self._call("Notify", GLib.Variant("(susssasa{sv}i)", (
                "Renamer", replaces, "", title, GLib.markup_escape_text(body), actions, hints, -1)),
                GLib.VariantType("(u)")).unpack()
        except GLib.Error as err:
            print(f"Notification failed: {err.message}", flush=True)
            return
        self.shown[ident] = (number, handlers)

    def withdraw(self, ident):
        if ident in self.shown:
            number, _handlers = self.shown.pop(ident)
            try:
                self._call("CloseNotification", GLib.Variant("(u)", (number,)))
            except GLib.Error:      # already closed
                pass

    def _signal(self, _bus, _sender, _path, _iface, signal, args):
        number, *rest = args.unpack()
        ident = next((k for k, v in self.shown.items() if v[0] == number), None)
        if ident is None:
            return
        if signal == "ActivationToken":
            self.tokens[number] = rest[0]
        elif signal == "NotificationClosed":
            self.shown.pop(ident)
            self.tokens.pop(number, None)
        elif signal == "ActionInvoked" and rest[0] in self.shown[ident][1]:
            action, target = self.shown[ident][1][rest[0]]
            self.on_action(action, target, self.tokens.pop(number, None))
