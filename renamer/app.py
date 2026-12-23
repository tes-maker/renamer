"""Watching service, notifications and GTK windows."""
import os
import signal
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, snap  # noqa: E402
from .analysis import Suggestion, analyse  # noqa: E402
from .config import DEFAULT_TEMPLATE, Config, local_category  # noqa: E402
from .i18n import tr  # noqa: E402
from .naming import (FIELDS, build_name, canonical_template, in_excluded_dir,  # noqa: E402
                     is_candidate_name, is_conventional, local_template, rename_unique,
                     slug, split_date, template_error)
from .watcher import Watcher  # noqa: E402

SETTLE = 2          # seconds without writes before a file is considered complete
COOLDOWN = 600      # do not ask again about the same file on every autosave
GROUP_FROM = 4      # from this many files, send a single grouped notification


class App(Adw.Application):
    def __init__(self, config=None):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.config = config
        self.settling = {}      # path -> (last event, size, requested by hand)
        self.proposals = {}     # path -> Suggestion
        self.analysing = set()
        self.last_asked = {}    # path -> time of the last suggestion
        self.batch = []
        self.window = None
        self.dialog = None
        self.notifier = None
        self.activation_token = None
        self.pool = ThreadPoolExecutor(1)

    # --- Startup ---------------------------------------------------------
    def do_startup(self):
        Adw.Application.do_startup(self)
        self.config = self.config or Config()
        for name, handler in (("rename", self._act_rename), ("edit", self._act_edit),
                              ("ignore", self._act_ignore), ("undo", self._act_undo)):
            action = Gio.SimpleAction.new(name, GLib.VariantType("s"))
            action.connect("activate", lambda _a, v, h=handler: h(v.get_string()))
            self.add_action(action)
        action = Gio.SimpleAction.new("open-window", None)
        action.connect("activate", lambda *_: self.activate())
        self.add_action(action)
        for sig in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self.quit)
        if snap.SNAP:
            self.notifier = snap.Notifier(self._notification_action)
            snap.enable_autostart()
        self.watcher = Watcher(self.file_saved, self.file_moved)
        self.apply_config()
        GLib.timeout_add_seconds(1, self._tick)
        self.hold()

    def apply_config(self):
        if self.config.active:
            self.watcher.start(self.config.folders)
        else:
            self.watcher.stop()

    def do_activate(self):
        if not self.window:
            self.window = MainWindow(self)
            self.window.connect("close-request", self._window_closed)
        self.present(self.window)

    def _window_closed(self, _w):
        self.window = None
        return False

    def do_open(self, files, _n, _hint):
        for f in files:
            path = f.get_path()
            if path and os.path.isfile(path):
                self.settling[os.path.abspath(path)] = (0, None, True)

    # --- Detection -------------------------------------------------------
    def file_saved(self, path):
        if is_candidate_name(os.path.basename(path), self.config.extra_excluded):
            manual = self.settling.get(path, (0, None, False))[2]
            self.settling[path] = (time.monotonic(), None, manual)

    def file_moved(self, old, new):
        """Manual rename: do not nag, but keep track of a pending file."""
        pending = self.settling.pop(old, None) or self.proposals.get(old)
        if old in self.proposals:
            self.drop(old)
        if pending:
            self.file_saved(new)

    def _wanted(self, path):
        cfg = self.config
        name = os.path.basename(path)
        if path in cfg.ignored or is_conventional(name, cfg.template, cfg.known_categories()):
            return False
        if any(new == path for _old, new in cfg.history):   # name already chosen by the user
            return False
        if time.monotonic() - self.last_asked.get(path, -COOLDOWN) < COOLDOWN:
            return False
        root = self.watcher.root_of(path)
        return bool(root) and not in_excluded_dir(path, root)

    def _tick(self):
        now = time.monotonic()
        for path, (when, size, manual) in list(self.settling.items()):
            if not manual and now - when < SETTLE:
                continue
            try:
                current = os.stat(path).st_size
            except OSError:
                del self.settling[path]
                continue
            folder, name = os.path.split(path)
            # Open in LibreOffice or still downloading: wait.
            # Renaming now would recreate the old name on the next Ctrl+S.
            busy = any(os.path.lexists(os.path.join(folder, n))
                       for n in (f".~lock.{name}#", name + ".part", name + ".crdownload"))
            if not manual and (busy or current != size):
                self.settling[path] = (now, current, manual)
                continue
            del self.settling[path]
            if manual or (current > 0 and self._wanted(path)):
                self.analysing.add(path)
                self.pool.submit(self._analyse, path, manual)
        if self.batch and not self.analysing:
            self._announce()
        return True

    def _analyse(self, path, manual):
        try:
            result = analyse(path, dict(self.config.categories))
        except Exception as err:  # a damaged file must not stop the service
            print(tr("Could not analyse {}: {}", path, err), flush=True)
            result = None
        GLib.idle_add(self._analysed, path, result, manual)

    def _analysed(self, path, suggestion, manual):
        self.analysing.discard(path)
        if suggestion and os.path.exists(path):
            self.proposals[path] = suggestion
            self.last_asked[path] = time.monotonic()
            if manual:
                self.edit(path)
            else:
                self.batch.append(path)
            self.refresh()
        return False

    # --- Notifications ---------------------------------------------------
    def name_for(self, s):
        return build_name(self.config.template, os.path.splitext(s.path)[1],
                          title=s.title, date=s.date, category=s.category)

    def _announce(self):
        paths, self.batch = [p for p in self.batch if p in self.proposals], []
        if len(paths) >= GROUP_FROM:
            self.notify_user("group", tr("{} files to rename", len(paths)), tr("Click to review them."),
                             ("open-window", None))
            return
        for path in paths:
            self.notify_user(path, tr("Rename “{}”?", os.path.basename(path)),
                             "→ " + self.name_for(self.proposals[path]), ("edit", path),
                             [(tr("Rename"), "rename", path), (tr("Edit…"), "edit", path),
                              (tr("Ignore"), "ignore", path)])

    def notify_user(self, ident, title, body, default=None, buttons=()):
        """default: (action, target); buttons: (label, action, target)."""
        if self.notifier:
            self.notifier.send(ident, title, body, default, buttons)
            return
        note = Gio.Notification.new(title)
        note.set_body(body)
        if default:
            action, target = default
            note.set_default_action_and_target(f"app.{action}", target and GLib.Variant("s", target))
        for label, action, target in buttons:
            note.add_button_with_target(label, f"app.{action}", GLib.Variant("s", target))
        self.send_notification(ident, note)

    def withdraw_user(self, ident):
        if self.notifier:
            self.notifier.withdraw(ident)
        else:
            self.withdraw_notification(ident)

    def _notification_action(self, action, target, token):
        self.activation_token = token
        self.activate_action(action, target and GLib.Variant("s", target))

    def present(self, window):
        if self.activation_token:   # lets the window take the focus on Wayland
            window.set_startup_id(self.activation_token)
            self.activation_token = None
        window.present()

    def error(self, text):
        print(text, flush=True)
        self.notify_user("error", tr("Could not rename"), text)

    # --- Actions ---------------------------------------------------------
    def drop(self, path):
        self.proposals.pop(path, None)
        self.withdraw_user(path)
        if self.dialog and self.dialog.path == path:
            self.dialog.close()
        self.refresh()

    def rename(self, path, new_name):
        try:
            target = str(rename_unique(path, new_name))
        except OSError as err:
            self.drop(path)
            self.error(f"{os.path.basename(path)} : {err.strerror}")
            return None
        self.drop(path)
        if target != path:
            self.config.record(path, target)
            self.notify_user("renamed", tr("File renamed"), os.path.basename(target),
                             buttons=[(tr("Undo"), "undo", target)])
            self.refresh()
        return target

    def _act_rename(self, path):
        if path in self.proposals:
            self.rename(path, self.name_for(self.proposals[path]))

    def _act_ignore(self, path):
        self.config.ignore(path)
        self.drop(path)

    def _act_edit(self, path):
        if path in self.proposals:
            self.edit(path)
        elif os.path.isfile(path):      # service restarted since the notification
            self.settling[path] = (0, None, True)

    def _act_undo(self, renamed):
        for old, new in reversed(self.config.history):
            if new != renamed:
                continue
            try:
                back = str(rename_unique(new, os.path.basename(old)))
            except OSError as err:
                self.error(f"{os.path.basename(new)} : {err.strerror}")
                return
            self.config.forget(old, new)
            self.config.ignore(back)
            self.withdraw_user("renamed")
            self.refresh()
            return

    def edit(self, path):
        if self.dialog:
            if self.dialog.path != path:
                self.dialog.close()
            else:
                self.present(self.dialog)
                return
        self.dialog = RenameWindow(self, self.proposals[path])
        self.dialog.connect("close-request", self._dialog_closed)
        self.present(self.dialog)

    def _dialog_closed(self, dialog):
        if self.dialog is dialog:
            self.dialog = None
        return False

    def refresh(self):
        if self.window:
            self.window.refresh_lists()


class RenameWindow(Adw.ApplicationWindow):
    def __init__(self, app, suggestion: Suggestion):
        super().__init__(application=app, title=tr("Rename file"), default_width=560)
        self.app, self.path = app, suggestion.path
        self.ext = os.path.splitext(self.path)[1]

        self.title_row = Adw.EntryRow(title=tr("Title"), text=suggestion.title)
        full = any(f in app.config.template for f in ("{date}", "{month}", "{day}"))
        self.date_row = Adw.EntryRow(title=tr("Date (YYYY-MM-DD)") if full else tr("Year"),
                                     text=suggestion.date if full else suggestion.date[:4])
        self.names = list(app.config.categories)
        if suggestion.category not in self.names:
            self.names.append(suggestion.category)
        self.category_row = Adw.ComboRow(title=tr("Category"),
                                         model=Gtk.StringList.new(self.names + [tr("New category…")]))
        self.category_row.set_selected(self.names.index(suggestion.category))
        self.new_category_row = Adw.EntryRow(title=tr("New category name"), visible=False)
        self.author_row = Adw.EntryRow(title=tr("Author or organisation (optional)"),
                                       visible="{author}" in app.config.template)

        group = Adw.PreferencesGroup(title=GLib.markup_escape_text(os.path.basename(self.path)),
                                     description=GLib.markup_escape_text(os.path.dirname(self.path)))
        look = Gtk.Button(icon_name="document-open-symbolic", tooltip_text=tr("Open file"),
                          valign=Gtk.Align.CENTER, css_classes=["flat"])
        look.connect("clicked", lambda *_: Gtk.FileLauncher.new(
            Gio.File.new_for_path(self.path)).launch(self, None, None))
        group.set_header_suffix(look)
        for row in (self.title_row, self.date_row, self.category_row, self.new_category_row, self.author_row):
            group.add(row)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=12,
                      margin_bottom=24, margin_start=24, margin_end=24)
        box.append(group)

        if suggestion.alternatives:
            others = Adw.PreferencesGroup(title=tr("Other titles found"))
            for text in suggestion.alternatives[:2]:
                row = Adw.ActionRow(title=GLib.markup_escape_text(text), activatable=True)
                row.connect("activated", lambda _r, t=text: self.title_row.set_text(t))
                others.add(row)
            box.append(others)

        self.preview = Gtk.Label(wrap=True, wrap_mode=2, selectable=True, css_classes=["title-4"])
        box.append(self.preview)

        buttons = Gtk.Box(spacing=12, homogeneous=True)
        ignore = Gtk.Button(label=tr("Don't ask again"))
        ignore.connect("clicked", lambda *_: app._act_ignore(self.path))
        later = Gtk.Button(label=tr("Later"))
        later.connect("clicked", lambda *_: self.close())
        self.ok = Gtk.Button(label=tr("Rename"), css_classes=["suggested-action"])
        self.ok.connect("clicked", self.confirm)
        for b in (ignore, later, self.ok):
            buttons.append(b)
        box.append(buttons)

        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar())
        self.set_content(view)
        self.set_default_widget(self.ok)
        for row in (self.title_row, self.date_row, self.new_category_row, self.author_row):
            row.connect("changed", self.update)
            row.connect("entry-activated", self.confirm)
        self.category_row.connect("notify::selected", self.update)
        keys = Gtk.ShortcutController()
        keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                           Gtk.CallbackAction.new(lambda *_: self.close() or True)))
        self.add_controller(keys)
        self.update()

    def chosen_category(self):
        i = self.category_row.get_selected()
        return self.names[i] if i < len(self.names) else self.new_category_row.get_text().strip()

    def update(self, *_):
        self.new_category_row.set_visible(self.category_row.get_selected() >= len(self.names))
        date = self.date_row.get_text().strip()
        date_ok = not date or split_date(date) is not None
        self.date_row.set_css_classes([] if date_ok else ["error"])
        valid = bool(slug(self.title_row.get_text())) and date_ok and bool(slug(self.chosen_category()))
        self.ok.set_sensitive(valid)
        self.new_name = build_name(self.app.config.template, self.ext, title=self.title_row.get_text(),
                                   date=date, category=self.chosen_category(),
                                   author=self.author_row.get_text()) if valid else ""
        self.preview.set_text(self.new_name or tr("Fill in the fields"))

    def confirm(self, *_):
        if not self.new_name:
            return
        cat = self.chosen_category()
        if cat not in self.app.config.categories:
            self.app.config.categories[cat] = [cat.lower()]
            self.app.config.save()
        self.app.rename(self.path, self.new_name)


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Renamer", default_width=640, default_height=720)
        self.app, self.cfg = app, app.config
        self.rows = []
        page = Adw.PreferencesPage()

        general = Adw.PreferencesGroup()
        self.switch = Adw.SwitchRow(title=tr("Watch for saved files"), active=self.cfg.active)
        self.switch.connect("notify::active", self.toggle)
        general.add(self.switch)
        page.add(general)

        self.pending = Adw.PreferencesGroup(title=tr("To rename"))
        self.done = Adw.PreferencesGroup(title=tr("Recent renames"))
        self.folders = Adw.PreferencesGroup(
            title=tr("Watched folders"),
            description=tr("Subfolders included. Programming projects are skipped."))
        add = Gtk.Button(icon_name="list-add-symbolic", tooltip_text=tr("Add a folder"),
                         css_classes=["flat"])
        add.connect("clicked", self.add_folder)
        self.folders.set_header_suffix(add)

        naming = Adw.PreferencesGroup(
            title=tr("Name format"),
            description=tr("Fields: {}", local_template(" ".join("{%s}" % f for f in FIELDS))))
        self.template = Adw.EntryRow(title=tr("Format"), text=local_template(self.cfg.template), show_apply_button=True)
        self.template.connect("apply", self.set_template)
        self.template.connect("changed", self.show_example)
        reset = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text=tr("Default format"),
                           valign=Gtk.Align.CENTER, css_classes=["flat"])
        reset.connect("clicked", self.reset_template)
        self.template.add_suffix(reset)
        self.example = Adw.ActionRow(title=tr("Example"), css_classes=["property"])
        self.excluded = Adw.EntryRow(title=tr("Other extensions to skip (e.g. csv zip)"),
                                     text=" ".join(self.cfg.extra_excluded), show_apply_button=True)
        self.excluded.connect("apply", self.set_excluded)
        for row in (self.template, self.example, self.excluded):
            naming.add(row)

        for group in (self.pending, self.folders, naming, self.done):
            page.add(group)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        self.toasts = Adw.ToastOverlay(child=view)
        self.set_content(self.toasts)
        self.show_example()
        self.refresh_lists()

    def _button(self, icon, tip, callback):
        b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER, css_classes=["flat"])
        b.connect("clicked", lambda *_: callback())
        return b

    def _row(self, group, title, subtitle, *buttons):
        row = Adw.ActionRow(title=GLib.markup_escape_text(title),
                            subtitle=GLib.markup_escape_text(subtitle))
        for b in buttons:
            row.add_suffix(b)
        group.add(row)
        self.rows.append((group, row))

    def refresh_lists(self):
        for group, row in self.rows:
            group.remove(row)
        self.rows = []
        app = self.app
        for path, s in list(app.proposals.items())[:100]:
            self._row(self.pending, os.path.basename(path), "→ " + app.name_for(s),
                      self._button("object-select-symbolic", tr("Rename"), lambda p=path: app._act_rename(p)),
                      self._button("document-edit-symbolic", tr("Edit"), lambda p=path: app._act_edit(p)),
                      self._button("window-close-symbolic", tr("Don't ask again"),
                                   lambda p=path: app._act_ignore(p)))
        self.pending.set_visible(bool(app.proposals))
        for folder in self.cfg.folders:
            self._row(self.folders, folder, "" if os.path.isdir(folder) else tr("Folder not found"),
                      self._button("user-trash-symbolic", tr("Stop watching"),
                                   lambda f=folder: self.remove_folder(f)))
        recent = self.cfg.history[-10:][::-1]
        for old, new in recent:
            self._row(self.done, os.path.basename(new), tr("Before: {}", os.path.basename(old)),
                      self._button("edit-undo-symbolic", tr("Undo"), lambda n=new: app._act_undo(n)))
        self.done.set_visible(bool(recent))

    def changed(self):
        self.cfg.save()
        self.app.apply_config()
        if self.app.watcher.error:
            self.toasts.add_toast(Adw.Toast(title=self.app.watcher.error))
        self.refresh_lists()

    def toggle(self, *_):
        self.cfg.active = self.switch.get_active()
        self.changed()

    def remove_folder(self, folder):
        self.cfg.folders.remove(folder)
        self.changed()

    def add_folder(self, *_):
        def chosen(dialog, result):
            try:
                path = dialog.select_folder_finish(result).get_path()
            except GLib.Error:  # selection cancelled
                return
            path = path and snap.real_path(path)
            if path and path not in self.cfg.folders:
                self.cfg.folders.append(path)
                self.changed()
        Gtk.FileDialog(title=tr("Folder to watch")).select_folder(self, None, chosen)

    def show_example(self, *_):
        text = canonical_template(self.template.get_text())
        error = template_error(text)
        self.example.set_subtitle(GLib.markup_escape_text(error or build_name(
            text, ".pdf", title=tr("Electricity March"), date="2026-03-14",
            category=local_category("Invoice"), author="EDF")))

    def set_template(self, *_):
        text = canonical_template(self.template.get_text())
        error = template_error(text)
        if error:
            self.toasts.add_toast(Adw.Toast(title=error))
            return
        self.cfg.template = text
        self.cfg.save()
        self.refresh_lists()

    def reset_template(self, *_):
        self.template.set_text(local_template(DEFAULT_TEMPLATE))
        self.set_template()

    def set_excluded(self, *_):
        self.cfg.extra_excluded = self.excluded.get_text().replace(",", " ").split()
        self.cfg.save()


def main():
    GLib.set_prgname(APP_ID)
    GLib.set_application_name("Renamer")
    return App().run(sys.argv)
