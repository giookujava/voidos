// VOID OS top-bar privacy indicator (GNOME Shell 48, ESM).
//
// Read-only: it never runs checks itself and never claims more than the
// report says. The report is written by void-status.service every 60 s;
// a missing, unreadable or stale (> 180 s) report is shown as "Unverified".

import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const STATUS_FILE = '/run/void/status.json';
const REFRESH_SECONDS = 60;
const STALE_SECONDS = 180;
const DASHBOARD_DESKTOP_ID = 'org.voidos.PrivacyDashboard.desktop';

const LABELS = {
    protected: 'Protected',
    warning: 'Attention',
    failed: 'Not protected',
    unverified: 'Unverified',
    not_available: 'Not available',
    info: 'Info',
};

function readReport() {
    try {
        const [ok, bytes] = GLib.file_get_contents(STATUS_FILE);
        if (!ok)
            return null;
        const report = JSON.parse(new TextDecoder().decode(bytes));
        const generated = Date.parse(report.generated_at);
        if (Number.isNaN(generated) || (Date.now() - generated) / 1000 > STALE_SECONDS) {
            report.overall = 'unverified';
            report.headline = 'Status is stale or missing: protection could not be verified.';
        }
        return report;
    } catch (e) {
        return null;
    }
}

const VoidIndicator = GObject.registerClass(
class VoidIndicator extends PanelMenu.Button {
    _init() {
        super._init(0.0, 'VOID Privacy Status');

        const box = new St.BoxLayout({style_class: 'void-indicator-box'});
        this._dot = new St.Widget({style_class: 'void-dot void-unverified', y_align: Clutter.ActorAlign.CENTER});
        this._label = new St.Label({text: LABELS.unverified, y_align: Clutter.ActorAlign.CENTER,
            style_class: 'void-indicator-label'});
        box.add_child(this._dot);
        box.add_child(this._label);
        this.add_child(box);

        this._headline = new PopupMenu.PopupMenuItem('', {reactive: false});
        this.menu.addMenuItem(this._headline);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._checksSection = new PopupMenu.PopupMenuSection();
        this.menu.addMenuItem(this._checksSection);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        const open = new PopupMenu.PopupMenuItem('Open Privacy Dashboard');
        open.connect('activate', () => {
            const app = Gio.DesktopAppInfo.new(DASHBOARD_DESKTOP_ID);
            if (app)
                app.launch([], null);
        });
        this.menu.addMenuItem(open);

        this.refresh();
    }

    refresh() {
        const report = readReport();
        const state = report?.overall ?? 'unverified';
        this._dot.style_class = `void-dot void-${state}`;
        this._label.text = LABELS[state] ?? LABELS.unverified;
        this._headline.label.text = report?.headline ??
            'No status report: protection could not be verified.';

        this._checksSection.removeAll();
        for (const check of report?.checks ?? []) {
            const item = new PopupMenu.PopupMenuItem(
                `${check.title}: ${LABELS[check.state] ?? check.state}`, {reactive: false});
            item.label.add_style_class_name(`void-text-${check.state}`);
            this._checksSection.addMenuItem(item);
        }
    }
});

export default class VoidPrivacyIndicatorExtension extends Extension {
    enable() {
        this._indicator = new VoidIndicator();
        Main.panel.addToStatusArea(this.uuid, this._indicator, 0, 'right');
        // One diagnostic journal line about the design integration (used by
        // tests/vm/design-tour.py): the real state of the dock extension.
        this._diag = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 20, () => {
            const dock = Main.extensionManager.lookup('dash-to-dock@micxgx.gmail.com');
            console.log(`void-design: dash-to-dock state=${dock ? dock.state : 'missing'}` +
                `${dock?.error ? ` error=${dock.error}` : ''}`);
            this._diag = null;
            return GLib.SOURCE_REMOVE;
        });
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, REFRESH_SECONDS, () => {
            this._indicator?.refresh();
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        if (this._diag) {
            GLib.source_remove(this._diag);
            this._diag = null;
        }
        if (this._timer) {
            GLib.source_remove(this._timer);
            this._timer = null;
        }
        this._indicator?.destroy();
        this._indicator = null;
    }
}
