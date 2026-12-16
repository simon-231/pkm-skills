const {
    Plugin, PluginSettingTab, Setting, MarkdownView, ItemView, Menu, Modal, Notice, TFile, Platform,
    editorInfoField, editorLivePreviewField, normalizePath, setIcon, debounce
} = require('obsidian');
const { Decoration, ViewPlugin, WidgetType } = require('@codemirror/view');

// A whole new page proposed by the AI carries `seitenstatus: vorschlag` in its frontmatter (older pages: `status`).
const PAGE_STATUS = 'vorschlag';
const VIEW_TYPE = 'ki-vorschlaege-uebersicht';
// Wiki and Arbeitsraum are the two areas where AI proposals appear.
const DEFAULT_FOLDERS = ['3 📖 Wiki', '4 🛠️ Arbeitsraum'];
const LEGACY_FOLDER = '2 📚 Teamwissen';
const FOLDER_MIGRATIONS = {
    '2 🎯 Unsere Vorhaben': '4 🛠️ Arbeitsraum',
    '2 🛠️ Arbeitsraum': '4 🛠️ Arbeitsraum',
    '4 📖 Wiki': '3 📖 Wiki',
    '5 📖 Wiki': '3 📖 Wiki',
    '4 📤 KI-Outputs': '5 📤 KI-Outputs'
};

/** Whether a path lies in one of the folders; an empty list means the whole vault. */
function inScope(path, folders) {
    if (!folders.length) return true;
    return folders.some(folder => path === folder || path.startsWith(folder + '/'));
}

/** Whether the frontmatter marks the whole page as a proposal. */
function isPageProposal(frontmatter) {
    const status = frontmatter?.seitenstatus ?? frontmatter?.status;
    const values = Array.isArray(status) ? status : [status];
    return values.some(value => typeof value === 'string' && value.trim().toLowerCase() === PAGE_STATUS);
}

// ---------------------------------------------------------------------------------------------
// CriticMarkup: finding proposals and computing the text that accepting or rejecting leaves.
// Pure functions on plain strings and offsets, so they can be tested without Obsidian.
// ---------------------------------------------------------------------------------------------

/** Frontmatter, fenced code blocks and inline code: ranges [from, to) in which marks are ignored. */
function protectedRanges(text) {
    const ranges = [];
    let start = 0;
    const frontmatter = /^---[ \t]*\r?\n[\s\S]*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|$)/.exec(text);
    if (frontmatter) {
        ranges.push([0, frontmatter[0].length]);
        start = frontmatter[0].length;
    }
    let offset = 0;
    let fence = null;
    let fenceFrom = 0;
    for (const line of text.split('\n')) {
        const open = /^ {0,3}(`{3,}|~{3,})/.exec(line);
        if (fence) {
            const close = /^ {0,3}(`{3,}|~{3,})[ \t]*\r?$/.exec(line);
            if (close && close[1][0] === fence[0] && close[1].length >= fence.length) {
                ranges.push([fenceFrom, offset + line.length]);
                fence = null;
            }
        } else if (open && offset >= start) {
            fence = open[1];
            fenceFrom = offset;
        }
        offset += line.length + 1;
    }
    if (fence) ranges.push([fenceFrom, text.length]);

    // Inline code: a run of backticks up to the next run of the same length on the same line.
    // A linear scan instead of a regular expression, so long lines full of backticks stay cheap.
    const blocks = ranges.slice();
    let lineStart = 0;
    for (const line of text.split('\n')) {
        const runs = [];
        for (let i = line.indexOf('`'); i !== -1; i = line.indexOf('`', i)) {
            let j = i;
            while (line[j] === '`') j++;
            runs.push([lineStart + i, j - i]);
            i = j;
        }
        const nextSame = new Array(runs.length).fill(-1);
        const seen = new Map();
        for (let k = runs.length - 1; k >= 0; k--) {
            nextSame[k] = seen.get(runs[k][1]) ?? -1;
            seen.set(runs[k][1], k);
        }
        for (let k = 0; k < runs.length; k++) {
            const close = nextSame[k];
            if (close === -1) continue;
            const from = runs[k][0];
            const to = runs[close][0] + runs[close][1];
            if (!blocks.some(([a, b]) => a < to && from < b)) ranges.push([from, to]);
            k = close;
        }
        lineStart += line.length + 1;
    }
    return ranges;
}

/**
 * All proposals in the text, in order. Each mark knows its type, the text before and after it,
 * the attached reason (a comment `{>>…<<}` directly after it, separated by at most one space or tab)
 * and the ranges that the editor shows as syntax or as added/removed text.
 */
function findMarks(text) {
    if (!/\{(?:\+\+|--|~~)/.test(text)) return [];
    // Blocked characters as prefix sums: whether a range touches protected text in constant time.
    const before = new Uint32Array(text.length + 1);
    const mask = new Uint8Array(text.length);
    for (const [a, b] of protectedRanges(text)) mask.fill(1, a, b);
    for (let i = 0; i < text.length; i++) before[i + 1] = before[i] + mask[i];
    const overlapsBlocked = (from, to) => before[Math.min(to, text.length)] - before[from] > 0;

    // indexOf with memory: the first occurrence at or after `from`. Positions only grow, so every
    // token is searched through the text at most once and a missing token is never searched again.
    const memo = new Map();
    const next = (token, from) => {
        const last = memo.get(token);
        if (last !== undefined && (last === -1 || last >= from)) return last;
        const found = text.indexOf(token, from);
        memo.set(token, found);
        return found;
    };

    const marks = [];
    let pos = 0;
    while (pos < text.length) {
        const opens = [['add', next('{++', pos)], ['del', next('{--', pos)], ['sub', next('{~~', pos)]]
            .filter(([, at]) => at !== -1);
        if (!opens.length) break;
        const [type, from] = opens.reduce((a, b) => (b[1] < a[1] ? b : a));
        let markTo = -1, arrow = -1;
        if (type === 'add') {
            const close = next('++}', from + 3);
            if (close !== -1) markTo = close + 3;
        } else if (type === 'del') {
            const close = next('--}', from + 3);
            if (close !== -1) markTo = close + 3;
        } else {
            arrow = next('~>', from + 3);
            const close = arrow === -1 ? -1 : next('~~}', arrow + 2);
            if (close !== -1) markTo = close + 3;
        }
        if (markTo === -1 || overlapsBlocked(from, markTo)) {
            pos = from + 1;
            continue;
        }

        const syntax = [[from, from + 3], [markTo - 3, markTo]];
        const parts = [];
        let oldText, newText;
        if (type === 'add') {
            oldText = '';
            newText = text.slice(from + 3, markTo - 3);
            parts.push([from + 3, markTo - 3, 'add']);
        } else if (type === 'del') {
            oldText = text.slice(from + 3, markTo - 3);
            newText = '';
            parts.push([from + 3, markTo - 3, 'del']);
        } else {
            oldText = text.slice(from + 3, arrow);
            newText = text.slice(arrow + 2, markTo - 3);
            syntax.push([arrow, arrow + 2]);
            parts.push([from + 3, arrow, 'del'], [arrow + 2, markTo - 3, 'add']);
        }

        // The reason: `{>>…<<}` directly after the mark, at most one space or tab in between.
        let to = markTo;
        let note = '';
        const noteFrom = text[markTo] === ' ' || text[markTo] === '\t' ? markTo + 1 : markTo;
        if (text.startsWith('{>>', noteFrom)) {
            const close = next('<<}', noteFrom + 3);
            if (close !== -1 && !overlapsBlocked(markTo, close + 3)) {
                to = close + 3;
                note = text.slice(noteFrom + 3, close).trim();
                syntax.push([noteFrom, noteFrom + 3, 'gap'], [close, to]);
                parts.push([noteFrom + 3, close, 'note']);
            }
        }
        marks.push({ type, from, markTo, to, old: oldText, new: newText, note, syntax, parts });
        pos = to;
    }
    return marks;
}

/** Identity of a mark beyond its position, to recognise it again after the note has changed. */
function markKey(mark) {
    return `${mark.type}\u0000${mark.old}\u0000${mark.new}\u0000${mark.note}`;
}

/**
 * The change that accepting or rejecting one mark makes: replace [from, to) with insert.
 * The reason disappears either way. If nothing is left, tidy up: a mark that filled whole lines
 * removes those lines, and a mark between two spaces or before punctuation takes one space with it.
 */
function changeFor(text, mark, accept) {
    const insert = accept ? mark.new : mark.old;
    let from = mark.from;
    let to = mark.to;
    if (insert === '') {
        const lineStart = text.lastIndexOf('\n', from - 1) + 1;
        let lineEnd = text.indexOf('\n', to);
        if (lineEnd === -1) lineEnd = text.length;
        const before = text.slice(lineStart, from);
        const after = text.slice(to, lineEnd);
        // A line that would keep nothing but its list or task marker counts as empty.
        const onlyMarker = /^[ \t]*(?:[-*+]|\d+[.)])(?:[ \t]+\[.\])?[ \t]*$/.test(before);
        if ((!before.trim() || onlyMarker) && !after.trim()) {
            from = lineStart;
            if (lineEnd < text.length) {
                to = lineEnd + 1;
                // Between two blank lines: keep only one of them.
                if (text.slice(0, from).endsWith('\n\n') && text[to] === '\n') to += 1;
            } else {
                to = lineEnd;
                if (from > 0) from -= 1;
            }
        } else if (/[ \t]$/.test(before) && (after === '' || /^[ \t.,;:!?)\]]/.test(after))) {
            from -= 1;
        }
    }
    return { from, to, insert };
}

/** Changes for several marks, without overlaps, ordered back to front so offsets stay valid. */
function changesFor(text, marks, accept) {
    const changes = [];
    let end = 0;
    for (const mark of [...marks].sort((a, b) => a.from - b.from)) {
        const change = changeFor(text, mark, accept);
        if (change.from < end) change.from = end;
        if (change.from > change.to) continue;
        changes.push(change);
        end = change.to;
    }
    return changes.reverse();
}

/** Apply back-to-front changes to a string (used by the tests and as a reference for the editor). */
function applyChanges(text, changes) {
    let result = text;
    for (const { from, to, insert } of changes) result = result.slice(0, from) + insert + result.slice(to);
    return result;
}

/** Settings from data.json, validated; always returns a fresh object. */
function normalizeSettings(data) {
    const settings = { folders: DEFAULT_FOLDERS.slice() };
    if (data && Array.isArray(data.folders)) {
        const migrated = data.folders.map(folder => {
            if (typeof folder !== 'string') return folder;
            const clean = folder.trim().replace(/^\/+|\/+$/g, '');
            return FOLDER_MIGRATIONS[clean] ?? folder;
        });
        settings.folders = parseFolders(migrated.join('\n'));
    }
    if (settings.folders.includes(LEGACY_FOLDER)) {
        for (const folder of DEFAULT_FOLDERS) {
            if (!settings.folders.includes(folder)) settings.folders.push(folder);
        }
    }
    if (settings.folders.length === DEFAULT_FOLDERS.length
        && DEFAULT_FOLDERS.every(folder => settings.folders.includes(folder))) {
        settings.folders = DEFAULT_FOLDERS.slice();
    }
    return settings;
}

/** One folder per line; trims slashes, drops empty lines, duplicates and anything with `..`. */
function parseFolders(value) {
    const folders = [];
    for (const raw of String(value).split(/\r?\n/)) {
        const folder = raw.trim().replace(/^\/+|\/+$/g, '');
        if (!folder || folder.split('/').some(part => part === '..' || part === '.')) continue;
        const normalized = normalizePath(folder);
        if (!folders.includes(normalized)) folders.push(normalized);
    }
    return folders;
}

// ---------------------------------------------------------------------------------------------
// Editor: colours, hidden syntax and the two buttons after every proposal.
// ---------------------------------------------------------------------------------------------

/** Small space in place of the hidden `{>>`, so the reason does not stick to the proposal. */
class GapWidget extends WidgetType {
    eq() {
        return true;
    }

    toDOM(view) {
        const gap = view.dom.ownerDocument.createElement('span');
        gap.className = 'kiv-gap';
        return gap;
    }
}

class ActionsWidget extends WidgetType {
    constructor(plugin, mark) {
        super();
        this.plugin = plugin;
        this.from = mark.from;
        this.key = markKey(mark);
    }

    eq(other) {
        return other.from === this.from && other.key === this.key;
    }

    toDOM(view) {
        const doc = view.dom.ownerDocument;
        const wrap = doc.createElement('span');
        wrap.className = 'kiv-actions';
        for (const [accept, icon, label] of [[true, 'check', 'Annehmen'], [false, 'x', 'Ablehnen']]) {
            const button = doc.createElement('button');
            button.type = 'button';
            button.className = `kiv-button ${accept ? 'kiv-accept' : 'kiv-reject'}`;
            button.setAttribute('aria-label', label);
            button.setAttribute('data-tooltip-position', 'top');
            setIcon(button, icon);
            // Keep the cursor where it is: the editor must not react to the press.
            button.addEventListener('mousedown', event => event.preventDefault());
            button.addEventListener('click', event => {
                event.preventDefault();
                event.stopPropagation();
                this.plugin.resolveInEditor(view, this.from, this.key, accept);
            });
            wrap.appendChild(button);
        }
        return wrap;
    }

    ignoreEvent() {
        return true;
    }
}

function proposalExtension(plugin) {
    const syntaxMark = Decoration.mark({ class: 'kiv-syntax' });
    const hidden = Decoration.replace({});
    const gap = Decoration.replace({ widget: new GapWidget() });
    const styles = {
        add: Decoration.mark({ class: 'kiv-add' }),
        del: Decoration.mark({ class: 'kiv-del' }),
        note: Decoration.mark({ class: 'kiv-note' })
    };

    const marksOf = view => {
        const info = view.state.field(editorInfoField, false);
        return findMarks(view.state.doc.toString());
    };

    const build = (view, marks) => {
        if (!marks.length) return Decoration.none;
        // In Live Preview the braces disappear unless the cursor is inside the proposal.
        const live = !!view.state.field(editorLivePreviewField, false);
        const selection = view.state.selection.ranges;
        const ranges = [];
        for (const mark of marks) {
            const editing = selection.some(range => range.from <= mark.to && range.to >= mark.from);
            for (const [from, to, kind] of mark.syntax) {
                const deco = !live || editing ? syntaxMark : kind === 'gap' ? gap : hidden;
                ranges.push(deco.range(from, to));
            }
            for (const [from, to, style] of mark.parts) if (to > from) ranges.push(styles[style].range(from, to));
            ranges.push(Decoration.widget({ widget: new ActionsWidget(plugin, mark), side: 1 }).range(mark.to));
        }
        return Decoration.set(ranges, true);
    };

    return ViewPlugin.fromClass(class {
        constructor(view) {
            this.marks = marksOf(view);
            this.decorations = build(view, this.marks);
        }

        update(update) {
            const modeChanged = update.startState.field(editorLivePreviewField, false)
                !== update.state.field(editorLivePreviewField, false);
            const reconfigured = update.transactions.some(tr => tr.reconfigured);
            if (update.docChanged || reconfigured) this.marks = marksOf(update.view);
            if (update.docChanged || reconfigured || modeChanged || (update.selectionSet && this.marks.length)) {
                this.decorations = build(update.view, this.marks);
            }
        }
    }, { decorations: value => value.decorations });
}

// ---------------------------------------------------------------------------------------------
// Side panel: every page in scope that has open proposals.
// ---------------------------------------------------------------------------------------------

class OverviewView extends ItemView {
    constructor(leaf, plugin) {
        super(leaf);
        this.plugin = plugin;
    }

    getViewType() { return VIEW_TYPE; }
    getDisplayText() { return 'KI-Vorschläge'; }
    getIcon() { return 'list-checks'; }

    async onOpen() {
        this.render();
        await this.plugin.ensureIndex();
        this.render();
    }

    render() {
        const el = this.contentEl;
        el.empty();
        el.addClass('kiv-overview');
        const index = this.plugin.index;
        const entries = index ? [...index.entries()].sort(([a], [b]) => a.localeCompare(b)) : [];
        const extra = this.plugin.openNotesOutsideIndex();
        const total = [...entries, ...extra].reduce((sum, [, entry]) => sum + entry.count + (entry.page ? 1 : 0), 0);
        const pages = entries.length + extra.length;

        const head = el.createDiv({ cls: 'kiv-overview-head' });
        head.createSpan({ cls: 'kiv-overview-total', text: index ? `${total} offen auf ${pages} ${pages === 1 ? 'Seite' : 'Seiten'}` : 'Wird gesucht …' });
        const reload = head.createEl('button', { cls: 'kiv-overview-reload', attr: { type: 'button', 'aria-label': 'Neu suchen' } });
        setIcon(reload, 'refresh-cw');
        reload.addEventListener('click', () => this.plugin.rebuildIndex());

        // Which folders are searched, with a way to change them.
        const scope = el.createDiv({ cls: 'kiv-overview-scope' });
        const folders = this.plugin.settings.folders;
        scope.createSpan({ text: folders.length ? `Durchsucht: ${folders.join(' · ')}` : 'Durchsucht: ganzer Vault' });
        const change = scope.createEl('a', { cls: 'kiv-overview-settings', text: 'Ordner ändern', attr: { href: '#' } });
        change.addEventListener('click', event => { event.preventDefault(); this.plugin.openSettings(); });

        if (extra.length) {
            el.createDiv({ cls: 'kiv-overview-section', text: 'Geöffnet, außerhalb dieser Ordner' });
            this.renderList(el, extra);
        }
        if (index && !entries.length && !extra.length) {
            el.createDiv({ cls: 'kiv-overview-empty', text: 'Keine offenen Vorschläge in diesen Ordnern.' });
            return;
        }
        if (entries.length) {
            if (extra.length) el.createDiv({ cls: 'kiv-overview-section', text: 'In den Ordnern' });
            this.renderList(el, entries);
        }
    }

    renderList(el, entries) {
        const list = el.createDiv({ cls: 'kiv-overview-list' });
        for (const [path, entry] of entries) {
            const item = list.createEl('button', { cls: 'kiv-overview-item', attr: { type: 'button' } });
            const text = item.createDiv({ cls: 'kiv-overview-text' });
            text.createDiv({ cls: 'kiv-overview-name', text: path.split('/').pop().replace(/\.md$/, '') });
            text.createDiv({ cls: 'kiv-overview-folder', text: path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '' });
            const badges = item.createDiv({ cls: 'kiv-overview-badges' });
            if (entry.page) badges.createSpan({ cls: 'kiv-badge kiv-badge-page', text: 'neue Seite' });
            if (entry.count) badges.createSpan({ cls: 'kiv-badge', text: String(entry.count) });
            item.addEventListener('click', () => this.plugin.openAt(path));
        }
    }
}

class ConfirmModal extends Modal {
    constructor(app, title, message, confirmText, onConfirm) {
        super(app);
        this.title = title;
        this.message = message;
        this.confirmText = confirmText;
        this.onConfirm = onConfirm;
    }

    onOpen() {
        this.titleEl.setText(this.title);
        this.contentEl.createEl('p', { text: this.message });
        const buttons = this.contentEl.createDiv({ cls: 'modal-button-container' });
        const confirm = buttons.createEl('button', { cls: 'mod-warning', text: this.confirmText });
        confirm.addEventListener('click', () => { this.close(); this.onConfirm(); });
        const cancel = buttons.createEl('button', { text: 'Abbrechen' });
        cancel.addEventListener('click', () => this.close());
    }

    onClose() {
        this.contentEl.empty();
    }
}

class KiVorschlaegeSettingTab extends PluginSettingTab {
    constructor(app, plugin) {
        super(app, plugin);
        this.plugin = plugin;
    }

    display() {
        const { containerEl } = this;
        containerEl.empty();
        new Setting(containerEl)
            .setName('Ordner für Übersicht und „Nächster Vorschlag“')
            .setDesc('Ein Ordner pro Zeile, relativ zum Vault. Leer = ganzer Vault. In der geöffneten Notiz wirken Hervorhebung und Knöpfe überall.')
            .addTextArea(text => {
                text.setValue(this.plugin.settings.folders.join('\n'));
                text.inputEl.rows = 5;
                text.onChange(value => {
                    this.plugin.settings.folders = parseFolders(value);
                    this.plugin.saveSettings();
                    this.plugin.rebuildSoon();
                });
            });
    }
}

// ---------------------------------------------------------------------------------------------
// Plugin
// ---------------------------------------------------------------------------------------------

module.exports = class KiVorschlaege extends Plugin {
    async onload() {
        this.unloaded = false;
        this.actions = new WeakMap(); // MarkdownView → header button
        this.banners = new WeakMap(); // MarkdownView → banner for a proposed page
        this.index = null; // path → { count, page }, built when first needed
        this.indexing = null;
        this.pending = new Set();
        this.saveQueue = Promise.resolve();

        let data = null;
        try {
            data = await this.loadData();
        } catch {
            new Notice('KI-Vorschläge: Einstellungen konnten nicht gelesen werden. Es gelten die Standardwerte.');
        }
        // Unloaded while the settings were loading: register nothing.
        if (this.unloaded) return;
        this.settings = normalizeSettings(data);
        this.addSettingTab(new KiVorschlaegeSettingTab(this.app, this));
        this.registerEditorExtension(proposalExtension(this));
        this.registerView(VIEW_TYPE, leaf => new OverviewView(leaf, this));
        this.addRibbonIcon('list-checks', 'KI-Vorschläge: Übersicht', () => this.openOverview());

        this.addCommand({
            id: 'accept-at-cursor', name: 'Vorschlag am Cursor annehmen', icon: 'check',
            editorCheckCallback: (checking, editor, ctx) => this.resolveAtCursor(checking, editor, ctx, true)
        });
        this.addCommand({
            id: 'reject-at-cursor', name: 'Vorschlag am Cursor ablehnen', icon: 'x',
            editorCheckCallback: (checking, editor, ctx) => this.resolveAtCursor(checking, editor, ctx, false)
        });
        this.addCommand({
            id: 'accept-all', name: 'Alle Vorschläge dieser Notiz annehmen', icon: 'check-check',
            checkCallback: checking => this.allCommand(checking, true)
        });
        this.addCommand({
            id: 'reject-all', name: 'Alle Vorschläge dieser Notiz ablehnen …', icon: 'x-circle',
            checkCallback: checking => this.allCommand(checking, false)
        });
        this.addCommand({
            id: 'next-proposal', name: 'Nächster Vorschlag', icon: 'arrow-down-to-line',
            callback: () => this.nextProposal()
        });
        this.addCommand({
            id: 'accept-page', name: 'Vorgeschlagene Seite annehmen', icon: 'file-check',
            checkCallback: checking => this.pageCommand(checking, true)
        });
        this.addCommand({
            id: 'reject-page', name: 'Vorgeschlagene Seite ablehnen …', icon: 'file-x',
            checkCallback: checking => this.pageCommand(checking, false)
        });
        this.addCommand({
            id: 'open-overview', name: 'Übersicht öffnen', icon: 'list-checks',
            callback: () => this.openOverview()
        });

        this.refreshSoon = debounce(() => this.refreshViews(), 250, true);
        this.updateIndexSoon = debounce(() => this.flushPending(), 500, true);
        this.rebuildSoon = debounce(() => this.rebuildIndex(false), 800, true);
        const refresh = () => this.refreshViews();
        this.registerEvent(this.app.workspace.on('layout-change', refresh));
        this.registerEvent(this.app.workspace.on('file-open', refresh));
        this.registerEvent(this.app.workspace.on('editor-change', () => this.refreshSoon()));
        this.registerEvent(this.app.workspace.on('editor-menu', (menu, editor, info) => this.fillEditorMenu(menu, editor, info)));
        this.registerEvent(this.app.metadataCache.on('changed', file => { this.refreshSoon(); this.queueIndex(file); }));
        this.registerEvent(this.app.vault.on('modify', file => this.queueIndex(file)));
        this.registerEvent(this.app.vault.on('delete', file => this.dropFromIndex(file.path)));
        this.registerEvent(this.app.vault.on('rename', (file, oldPath) => {
            this.dropFromIndex(oldPath);
            this.queueIndex(file);
            refresh();
        }));
        this.app.workspace.onLayoutReady(refresh);
    }

    onunload() {
        this.unloaded = true;
    }

    /** Write a snapshot of the settings after earlier saves, so an older save never wins. */
    saveSettings() {
        const data = JSON.parse(JSON.stringify(this.settings));
        this.saveQueue = this.saveQueue.then(() => this.saveData(data)).catch(error => {
            new Notice('Einstellungen konnten nicht gespeichert werden: ' + (error instanceof Error ? error.message : String(error)));
        });
        return this.saveQueue;
    }

    // --- Resolving proposals in the open note ------------------------------------------------

    /** Button click in the editor: find the mark again (the note may have changed) and resolve it. */
    resolveInEditor(cmView, from, key, accept) {
        const info = cmView.state.field(editorInfoField, false);
        const text = cmView.state.doc.toString();
        const mark = findMarks(text).find(m => m.from === from && markKey(m) === key);
        if (!mark) {
            new Notice('Der Vorschlag hat sich inzwischen geändert. Bitte noch einmal tippen.');
            return;
        }
        const change = changeFor(text, mark, accept);
        const editor = info?.editor;
        if (editor) {
            editor.transaction({ changes: [{ from: editor.offsetToPos(change.from), to: editor.offsetToPos(change.to), text: change.insert }] });
        } else {
            cmView.dispatch({ changes: { from: change.from, to: change.to, insert: change.insert } });
        }
        this.refreshSoon();
    }

    resolveAtCursor(checking, editor, ctx, accept) {
        const text = editor.getValue();
        const cursor = editor.posToOffset(editor.getCursor());
        const mark = findMarks(text).find(m => m.from <= cursor && cursor <= m.to);
        if (!mark) return false;
        if (!checking) {
            const change = changeFor(text, mark, accept);
            editor.transaction({ changes: [{ from: editor.offsetToPos(change.from), to: editor.offsetToPos(change.to), text: change.insert }] });
            this.refreshSoon();
        }
        return true;
    }

    allCommand(checking, accept) {
        const view = this.app.workspace.getActiveViewOfType(MarkdownView);
        if (!view?.file) return false;
        if (!findMarks(this.textOf(view)).length) return false;
        if (!checking) accept ? this.resolveAll(view, true) : this.confirmRejectAll(view);
        return true;
    }

    /** Rejecting every proposal of a note asks first; one undo would still bring them all back. */
    confirmRejectAll(view) {
        const file = view.file;
        if (!file) return;
        const count = findMarks(this.textOf(view)).length;
        if (!count) return;
        const what = count === 1 ? 'Der Vorschlag' : `Alle ${count} Vorschläge`;
        new ConfirmModal(this.app, 'Alle Vorschläge ablehnen?',
            `${what} in „${file.basename}“ ${count === 1 ? 'wird' : 'werden'} abgelehnt; der Text bleibt, wie er vorher war. Rückgängig ist danach noch möglich.`,
            'Alle ablehnen', () => this.resolveAll(view, false)).open();
    }

    /** Context menu of the note: the proposal under the cursor and all proposals of the note. */
    fillEditorMenu(menu, editor, info) {
        const file = info?.file;
        if (!file) return;
        const view = info instanceof MarkdownView ? info : this.app.workspace.getActiveViewOfType(MarkdownView);
        if (!view || view.file !== file) return;
        const text = editor.getValue();
        const marks = findMarks(text);
        if (!marks.length) return;
        const cursor = editor.posToOffset(editor.getCursor());
        const here = marks.find(m => m.from <= cursor && cursor <= m.to);
        menu.addSeparator();
        if (here) {
            const resolve = accept => this.resolveAtCursor(false, editor, { file }, accept);
            menu.addItem(item => item.setTitle('Diesen Vorschlag annehmen').setIcon('check').onClick(() => resolve(true)));
            menu.addItem(item => item.setTitle('Diesen Vorschlag ablehnen').setIcon('x').onClick(() => resolve(false)));
        }
        const all = marks.length === 1 ? 'den Vorschlag' : `alle ${marks.length}`;
        menu.addItem(item => item.setTitle(`KI-Vorschläge: ${all} annehmen`).setIcon('check-check')
            .onClick(() => this.resolveAll(view, true)));
        menu.addItem(item => item.setTitle(`KI-Vorschläge: ${all} ablehnen …`).setIcon('x-circle')
            .onClick(() => this.confirmRejectAll(view)));
    }

    /** Accept or reject every proposal in the note as one edit, so one undo restores them all. */
    async resolveAll(view, accept) {
        if (!view.file) return;
        await this.toSource(view);
        const editor = view.editor;
        const text = editor.getValue();
        const marks = findMarks(text);
        if (!marks.length) return;
        const changes = changesFor(text, marks, accept).map(({ from, to, insert }) => ({
            from: editor.offsetToPos(from), to: editor.offsetToPos(to), text: insert
        }));
        editor.transaction({ changes });
        const undo = Platform.isMobile ? 'der Rückgängig-Taste' : Platform.isMacOS ? '⌘Z' : 'Strg+Z';
        const count = marks.length === 1 ? 'Ein Vorschlag' : `${marks.length} Vorschläge`;
        new Notice(`${count} ${accept ? 'angenommen' : 'abgelehnt'}. Rückgängig mit ${undo}.`);
        this.refreshSoon();
    }

    // --- Whole pages proposed by the AI -------------------------------------------------------

    pageCommand(checking, accept) {
        const view = this.app.workspace.getActiveViewOfType(MarkdownView);
        const file = view?.file;
        if (!file || !this.isProposedPage(file)) return false;
        if (!checking) accept ? this.acceptPage(file) : this.rejectPage(file);
        return true;
    }

    isProposedPage(file) {
        return isPageProposal(this.app.metadataCache.getFileCache(file)?.frontmatter);
    }

    async acceptPage(file) {
        try {
            await this.app.fileManager.processFrontMatter(file, frontmatter => { delete frontmatter.seitenstatus; delete frontmatter.status; });
            new Notice(`„${file.basename}“ übernommen.`);
        } catch (error) {
            new Notice('Seite konnte nicht übernommen werden: ' + (error instanceof Error ? error.message : String(error)));
        }
    }

    /** Rejecting a page moves it to the trash; because that removes a whole file, it asks first. */
    rejectPage(file) {
        new ConfirmModal(this.app, 'Vorgeschlagene Seite ablehnen?',
            `„${file.basename}“ kommt in den Papierkorb und lässt sich von dort wiederherstellen.`,
            'In den Papierkorb', async () => {
                try {
                    if (this.app.fileManager.trashFile) await this.app.fileManager.trashFile(file);
                    else await this.app.vault.trash(file, true);
                    new Notice(`„${file.basename}“ abgelehnt.`);
                } catch (error) {
                    new Notice('Seite konnte nicht abgelehnt werden: ' + (error instanceof Error ? error.message : String(error)));
                }
            }).open();
    }

    // --- Header button and banner -------------------------------------------------------------

    textOf(view) {
        return view.editor?.getValue() ?? view.data ?? '';
    }

    /** Header button with the number of open proposals, and the banner on proposed pages. */
    refreshViews() {
        if (this.unloaded) return;
        for (const leaf of this.app.workspace.getLeavesOfType('markdown')) {
            const view = leaf.view;
            if (!(view instanceof MarkdownView)) continue;
            const file = view.file;
            const active = !!file;
            const count = active ? findMarks(this.textOf(view)).length : 0;
            const page = active && this.isProposedPage(file);

            let action = this.actions.get(view);
            if (!action && (count || page)) {
                action = view.addAction('list-checks', 'KI-Vorschläge', event => this.openMenu(view, event));
                action.addClass('kiv-action');
                this.actions.set(view, action);
                this.register(() => action.remove());
            }
            if (action) {
                action.toggle(count > 0 || page);
                action.setAttribute('data-count', String(count + (page ? 1 : 0)));
            }
            this.renderBanner(view, page);
        }
        this.renderOverview();
    }

    renderBanner(view, show) {
        let banner = this.banners.get(view);
        if (!show) {
            banner?.remove();
            this.banners.delete(view);
            return;
        }
        if (banner?.isConnected) return;
        const doc = view.contentEl.ownerDocument;
        banner = doc.createElement('div');
        banner.className = 'kiv-banner';
        const text = doc.createElement('span');
        text.className = 'kiv-banner-text';
        text.textContent = 'Neue Seite, von der KI vorgeschlagen.';
        banner.appendChild(text);
        for (const [accept, label] of [[true, 'Annehmen'], [false, 'Ablehnen …']]) {
            const button = doc.createElement('button');
            button.type = 'button';
            button.className = accept ? 'mod-cta' : '';
            button.textContent = label;
            button.addEventListener('click', () => view.file && (accept ? this.acceptPage(view.file) : this.rejectPage(view.file)));
            banner.appendChild(button);
        }
        view.contentEl.insertAdjacentElement('beforebegin', banner);
        this.banners.set(view, banner);
        this.register(() => banner.remove());
    }

    openMenu(view, event) {
        const file = view.file;
        if (!file) return;
        const count = findMarks(this.textOf(view)).length;
        const page = this.isProposedPage(file);
        const menu = new Menu();
        if (count) {
            menu.addItem(item => item.setTitle(count === 1 ? 'Vorschlag annehmen' : `Alle ${count} annehmen`)
                .setIcon('check-check').onClick(() => this.resolveAll(view, true)));
            menu.addItem(item => item.setTitle(count === 1 ? 'Vorschlag ablehnen …' : `Alle ${count} ablehnen …`)
                .setIcon('x-circle').onClick(() => this.confirmRejectAll(view)));
            menu.addItem(item => item.setTitle('Nächster Vorschlag').setIcon('arrow-down-to-line')
                .onClick(() => this.nextProposal()));
        }
        if (page) {
            menu.addSeparator();
            menu.addItem(item => item.setTitle('Seite annehmen').setIcon('file-check').onClick(() => this.acceptPage(file)));
            menu.addItem(item => item.setTitle('Seite ablehnen …').setIcon('file-x').onClick(() => this.rejectPage(file)));
        }
        menu.addSeparator();
        menu.addItem(item => item.setTitle('Übersicht öffnen').setIcon('list-checks').onClick(() => this.openOverview()));
        menu.showAtMouseEvent(event);
    }

    // --- Navigation ---------------------------------------------------------------------------

    async toSource(view) {
        if (view.getMode() !== 'source') await view.setState({ ...view.getState(), mode: 'source' }, { history: false });
    }

    jumpTo(editor, mark) {
        const from = editor.offsetToPos(mark.from);
        editor.setCursor(from);
        editor.scrollIntoView({ from, to: editor.offsetToPos(mark.to) }, true);
    }

    /** The next proposal after the cursor; at the end of the note the next page in the overview. */
    async nextProposal() {
        const view = this.app.workspace.getActiveViewOfType(MarkdownView);
        const current = view?.file ? view.file.path : null;
        if (current) {
            await this.toSource(view);
            const editor = view.editor;
            const marks = findMarks(editor.getValue());
            const cursor = editor.posToOffset(editor.getCursor());
            const next = marks.find(m => m.from > cursor);
            if (next) return this.jumpTo(editor, next);
        }
        await this.ensureIndex();
        const paths = [...this.index.keys()].sort((a, b) => a.localeCompare(b));
        const others = paths.filter(path => path !== current);
        const target = others.find(path => current && path.localeCompare(current) > 0) ?? others[0] ?? current;
        if (!target || !this.index.has(target)) {
            new Notice('Keine offenen Vorschläge.');
            return;
        }
        await this.openAt(target);
    }

    /** Open a page and put the cursor on its first proposal. */
    async openAt(path) {
        const file = this.app.vault.getAbstractFileByPath(path);
        if (!(file instanceof TFile)) return;
        const leaf = this.app.workspace.getLeaf(false);
        await leaf.openFile(file);
        const view = leaf.view;
        if (!(view instanceof MarkdownView)) return;
        await this.toSource(view);
        const first = findMarks(view.editor.getValue())[0];
        if (first) this.jumpTo(view.editor, first);
    }

    // --- Index for overview and navigation ------------------------------------------------------

    async openOverview() {
        let leaf = this.app.workspace.getLeavesOfType(VIEW_TYPE)[0];
        if (!leaf) {
            leaf = this.app.workspace.getRightLeaf(false);
            if (!leaf) return;
            await leaf.setViewState({ type: VIEW_TYPE, active: true });
        }
        this.app.workspace.revealLeaf(leaf);
    }

    /** Notes open in the workspace that have proposals but lie outside the searched folders. */
    openNotesOutsideIndex() {
        const found = new Map();
        for (const leaf of this.app.workspace.getLeavesOfType('markdown')) {
            const view = leaf.view;
            const file = view instanceof MarkdownView ? view.file : null;
            if (!file || found.has(file.path)) continue;
            if (this.index?.has(file.path) || inScope(file.path, this.settings.folders)) continue;
            const count = findMarks(this.textOf(view)).length;
            const page = this.isProposedPage(file);
            if (count || page) found.set(file.path, { count, page });
        }
        return [...found.entries()].sort(([a], [b]) => a.localeCompare(b));
    }

    /** Open this plugin's settings; the settings dialog has no public API, so fall back to a hint. */
    openSettings() {
        const setting = this.app.setting;
        if (setting && typeof setting.open === 'function' && typeof setting.openTabById === 'function') {
            setting.open();
            setting.openTabById(this.manifest.id);
        } else {
            new Notice('Einstellungen → Community-Plugins → KI-Vorschläge');
        }
    }

    renderOverview() {
        for (const leaf of this.app.workspace.getLeavesOfType(VIEW_TYPE)) {
            if (leaf.view instanceof OverviewView) leaf.view.render();
        }
    }

    ensureIndex() {
        if (this.index) return Promise.resolve(this.index);
        if (!this.indexing) {
            this.indexing = this.buildIndex().finally(() => { this.indexing = null; });
        }
        return this.indexing;
    }

    rebuildIndex(show = true) {
        if (!this.index && !show) return;
        this.index = null;
        this.renderOverview();
        this.ensureIndex().then(() => this.renderOverview());
    }

    async buildIndex() {
        const index = new Map();
        for (const file of this.app.vault.getMarkdownFiles()) {
            if (this.unloaded) return index;
            if (!inScope(file.path, this.settings.folders)) continue;
            const entry = await this.entryFor(file);
            if (entry) index.set(file.path, entry);
        }
        this.index = index;
        return index;
    }

    async entryFor(file) {
        let count = 0;
        try {
            count = findMarks(await this.app.vault.cachedRead(file)).length;
        } catch {
            return null;
        }
        const page = this.isProposedPage(file);
        return count || page ? { count, page } : null;
    }

    queueIndex(file) {
        if (!this.index || !(file instanceof TFile) || file.extension !== 'md') return;
        this.pending.add(file.path);
        this.updateIndexSoon();
    }

    async flushPending() {
        const paths = [...this.pending];
        this.pending.clear();
        if (!this.index) return;
        for (const path of paths) {
            const file = this.app.vault.getAbstractFileByPath(path);
            const entry = file instanceof TFile && inScope(path, this.settings.folders) ? await this.entryFor(file) : null;
            if (!this.index) return;
            if (entry) this.index.set(path, entry);
            else this.index.delete(path);
        }
        this.renderOverview();
    }

    dropFromIndex(path) {
        if (this.index?.delete(path)) this.renderOverview();
    }
};

module.exports.internals = {
    findMarks, changeFor, changesFor, applyChanges, protectedRanges, markKey, proposalExtension,
    inScope, isPageProposal, normalizeSettings, parseFolders, DEFAULT_FOLDERS
};
