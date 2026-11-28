"""Privacy Dashboard window (GTK4 + libadwaita).

Unprivileged and read-only: it reads /run/void/status.json through
void_dashboard.model and refreshes every 60 seconds. It cannot change any
setting; actions that need privileges will go through the planned
org.voidos.Helper1 D-Bus interface (docs/applications.md).
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from . import model  # noqa: E402

APP_ID = "org.voidos.PrivacyDashboard"
REFRESH_SECONDS = 60
esc = GLib.markup_escape_text  # rows render Pango markup; report text is data

CSS = """
.void-pill { padding: 2px 10px; border-radius: 999px; font-weight: 600; font-size: 0.85em; }
.void-protected { background: alpha(#34C759, 0.18); color: #34C759; }
.void-warning { background: alpha(#FFB340, 0.18); color: #FFB340; }
.void-failed { background: alpha(#FF453A, 0.18); color: #FF453A; }
.void-unverified, .void-not_available, .void-info { background: alpha(#90949A, 0.18); color: #90949A; }
.void-headline { font-size: 1.25em; font-weight: 600; }
"""


def _pill(state: str, text: str) -> Gtk.Label:
    label = Gtk.Label(label=text, valign=Gtk.Align.CENTER)
    label.add_css_class("void-pill")
    label.add_css_class(f"void-{state}")
    return label


class DashboardWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Privacy Dashboard",
                         default_width=560, default_height=720)
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh")
        refresh.connect("clicked", lambda *_: self.refresh())
        header.pack_end(refresh)
        toolbar.add_top_bar(header)

        self._page = Adw.PreferencesPage()
        toolbar.set_content(self._page)
        self.set_content(toolbar)
        self._groups = []
        self.refresh()
        GLib.timeout_add_seconds(REFRESH_SECONDS, self._on_timer)

    def _on_timer(self) -> bool:
        self.refresh()
        return GLib.SOURCE_CONTINUE

    def refresh(self) -> None:
        for g in self._groups:
            self._page.remove(g)
        self._groups = []
        m = model.load()

        head = Adw.PreferencesGroup()
        row = Adw.ActionRow(title=esc(m.headline or m.overall_label),
                            subtitle=f"Updated {m.generated_at}" if m.generated_at
                            else "No report")
        row.add_suffix(_pill(m.overall, m.overall_label))
        head.add(row)
        self._add(head)

        if m.warnings:
            warn = Adw.PreferencesGroup(title="Security warnings")
            for w in m.warnings:
                warn.add(Adw.ActionRow(title=esc(w)))
            self._add(warn)

        for name, rows in m.sections:
            group = Adw.PreferencesGroup(title=name)
            for r in rows:
                if r.details:
                    ar = Adw.ExpanderRow(title=esc(r.title), subtitle=esc(r.summary))
                    for d in r.details:
                        ar.add_row(Adw.ActionRow(title=esc(d)))
                else:
                    ar = Adw.ActionRow(title=esc(r.title), subtitle=esc(r.summary))
                ar.add_suffix(_pill(r.state, r.label))
                group.add(ar)
            self._add(group)

    def _add(self, group) -> None:
        self._page.add(group)
        self._groups.append(group)


class DashboardApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.connect("activate", self._on_activate)

    def _on_activate(self, app):
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.PREFER_DARK)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win = self.get_active_window() or DashboardWindow(self)
        win.present()


def main() -> int:
    return DashboardApp().run(None)
