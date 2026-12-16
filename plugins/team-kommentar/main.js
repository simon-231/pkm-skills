const { Plugin, PluginSettingTab, Setting, MarkdownView, Modal, Notice } = require('obsidian');

const STORAGE_KEY = 'pkm-kommentar-autor';
const TIME_ZONE = 'Europe/Berlin';
const BRAIN_CONFIG_PATH = '9 ⚙️ System/Verarbeitung/brain.json';
const AUTHORS = [];
const AKTEURE_FOLDER = '3 📖 Wiki/👥 Akteure/';
const LEGACY_AKTEURE_FOLDER = '5 📖 Wiki/👥 Akteure/';
const PERSON_FALLBACKS = {};

async function readBrainConfig(app) {
    try {
        const adapter = app?.vault?.adapter;
        if (!adapter || typeof adapter.exists !== 'function' || typeof adapter.read !== 'function') {
            return { modus: 'solo', autoren: [] };
        }
        if (!(await adapter.exists(BRAIN_CONFIG_PATH))) {
            return { modus: 'solo', autoren: [] };
        }
        const parsed = JSON.parse(await adapter.read(BRAIN_CONFIG_PATH));
        const modus = String(parsed?.modus || 'solo').trim().toLowerCase() === 'team' ? 'team' : 'solo';
        const autoren = Array.isArray(parsed?.autoren) && parsed.autoren.length
            ? parsed.autoren.map(x => String(x).trim()).filter(Boolean)
            : [];
        return { modus, autoren };
    } catch {
        return { modus: 'solo', autoren: [] };
    }
}

function mapOsUsername(username, authors = AUTHORS) {
    if (typeof username !== 'string') return '';
    const lower = username.trim().toLowerCase();
    if (!lower) return '';
    for (const name of authors) {
        const key = String(name).trim().toLowerCase();
        if (key && lower.includes(key)) return name;
    }
    return '';
}

function readOsUsername() {
    try {
        const os = require('os');
        return typeof os?.userInfo === 'function' ? (os.userInfo()?.username ?? '') : '';
    } catch {
        return '';
    }
}

function getStoredAuthor(app, authors = AUTHORS) {
    try {
        const stored = typeof app?.loadLocalStorage === 'function' ? app.loadLocalStorage(STORAGE_KEY) : '';
        return authors.includes(stored) ? stored : '';
    } catch {
        return '';
    }
}

function saveStoredAuthor(app, author, authors = AUTHORS) {
    if (!authors.includes(author)) return false;
    if (typeof app?.saveLocalStorage === 'function') {
        app.saveLocalStorage(STORAGE_KEY, author);
        return true;
    }
    return false;
}

function detectAuthorSync(app, osUsername = readOsUsername(), authors = AUTHORS) {
    const stored = getStoredAuthor(app, authors);
    if (stored) return stored;
    return mapOsUsername(osUsername, authors);
}

function resolvePersonPage(app, author) {
    const fallback = PERSON_FALLBACKS[author] || author;
    const files = typeof app?.vault?.getMarkdownFiles === 'function' ? app.vault.getMarkdownFiles() : [];
    const candidates = files
        .filter(file => typeof file?.path === 'string'
            && (file.path.startsWith(AKTEURE_FOLDER) || file.path.startsWith(LEGACY_AKTEURE_FOLDER)))
        .map(file => file.basename || file.path.split('/').pop().replace(/\.md$/i, ''))
        .filter(stem => stem === author || stem.startsWith(`${author} (`))
        .sort((a, b) => b.length - a.length || a.localeCompare(b));
    return candidates[0] || fallback;
}

function formatTimestamp(date = new Date(), timeZone = TIME_ZONE) {
    const parts = Object.fromEntries(new Intl.DateTimeFormat('de-DE', {
        timeZone,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: 'h23'
    }).formatToParts(date).map(part => [part.type, part.value]));
    return `${parts.day}.${parts.month}.${parts.year} ${parts.hour}:${parts.minute}`;
}

function buildCommentEdit(docText, fromOffset, toOffset, personPage, author, timestamp) {
    const start = Math.max(0, Math.min(fromOffset, toOffset, docText.length));
    const end = Math.max(start, Math.min(Math.max(fromOffset, toOffset), docText.length));
    const before = docText.slice(0, start);
    const selected = docText.slice(start, end);
    const after = docText.slice(end);
    const beforeUnix = before.replace(/\r\n/g, '\n');
    const afterUnix = after.replace(/\r\n/g, '\n');

    const cleanSelection = selected.replace(/\r\n/g, '\n').replace(/^\n+|\n+$/g, '');
    const bodyLines = cleanSelection ? cleanSelection.split('\n').map(line => `> ${line}`) : ['> '];
    const header = author && personPage
        ? `> [!kommentar] [[${personPage}|${author}]] · ${timestamp}`
        : author
            ? `> [!kommentar] ${author} · ${timestamp}`
            : `> [!kommentar] ${timestamp}`;
    const callout = `${header}\n${bodyLines.join('\n')}`;

    let prefix = '';
    if (beforeUnix.length > 0) {
        if (beforeUnix.endsWith('\n\n')) prefix = '';
        else if (beforeUnix.endsWith('\n')) prefix = (/^[ \t]*$/.test(beforeUnix.slice(beforeUnix.lastIndexOf('\n', beforeUnix.length - 2) + 1, -1)) ? '' : '\n');
        else prefix = '\n\n';
    }

    let suffix = '';
    if (afterUnix.length > 0) {
        if (afterUnix.startsWith('\n\n')) suffix = '';
        else if (afterUnix.startsWith('\n')) {
            const nextBreak = afterUnix.indexOf('\n', 1);
            const nextLine = nextBreak === -1 ? afterUnix.slice(1) : afterUnix.slice(1, nextBreak);
            suffix = /^[ \t]*$/.test(nextLine) ? '' : '\n';
        } else {
            suffix = '\n\n';
        }
    }

    const insert = prefix + callout + suffix;
    const cursorOffset = start + prefix.length + callout.length;
    return { from: start, to: end, insert, cursorOffset };
}

class AuthorSelectModal extends Modal {
    constructor(app, authors, onChoose) {
        super(app);
        this.authors = Array.isArray(authors) && authors.length ? authors : AUTHORS;
        this.onChoose = onChoose;
        this.resolved = false;
    }

    onOpen() {
        this.titleEl.setText('Wer kommentiert auf diesem Gerät?');
        this.contentEl.empty();
        this.contentEl.createEl('p', {
            cls: 'tk-modal-hint',
            text: 'Die Auswahl wird nur lokal auf diesem Gerät gespeichert (nicht synchronisiert).'
        });
        const row = this.contentEl.createDiv({ cls: 'tk-author-buttons' });
        for (const name of this.authors) {
            const btn = row.createEl('button', { text: name, attr: { type: 'button' } });
            btn.addEventListener('click', () => {
                this.resolved = true;
                saveStoredAuthor(this.app, name, this.authors);
                this.close();
                this.onChoose(name);
            });
        }
    }

    onClose() {
        this.contentEl.empty();
        if (!this.resolved) this.onChoose('');
    }
}

class TeamKommentarSettingTab extends PluginSettingTab {
    constructor(app, plugin) {
        super(app, plugin);
        this.plugin = plugin;
    }

    display() {
        void this.renderSettings();
    }

    async renderSettings() {
        const { containerEl } = this;
        containerEl.empty();
        const cfg = await readBrainConfig(this.app);
        const authors = cfg.autoren;
        if (cfg.modus === 'solo' || !authors.length) {
            containerEl.createEl('p', {
                text: 'Solo-Modus aktiv (brain.json): Kommentare werden kompakt ohne Autorennamen eingefügt.'
            });
            return;
        }
        const stored = getStoredAuthor(this.app, authors);
        const osGuess = mapOsUsername(readOsUsername(), authors);
        const desc = osGuess
            ? `Wird nur lokal auf diesem Gerät gespeichert (localStorage), nie in data.json. Automatisch erkannt über System-Login: ${osGuess}.`
            : 'Wird nur lokal auf diesem Gerät gespeichert (localStorage), nie in data.json.';

        new Setting(containerEl)
            .setName('Lokaler Autor auf diesem Gerät')
            .setDesc(desc)
            .addDropdown(dropdown => {
                dropdown.addOption('', osGuess ? `Automatisch (${osGuess})` : 'Beim nächsten Kommentar fragen');
                for (const name of authors) dropdown.addOption(name, name);
                dropdown.setValue(stored);
                dropdown.onChange(value => {
                    if (!value) {
                        if (typeof this.app?.saveLocalStorage === 'function') this.app.saveLocalStorage(STORAGE_KEY, null);
                    } else {
                        saveStoredAuthor(this.app, value, authors);
                    }
                    new Notice(value ? `Team-Kommentar: Lokaler Autor auf „${value}“ gesetzt.` : 'Team-Kommentar: Lokaler Autor zurückgesetzt.');
                });
            });
    }
}

module.exports = class TeamKommentar extends Plugin {
    async onload() {
        this.actions = new WeakMap();
        this.addSettingTab(new TeamKommentarSettingTab(this.app, this));

        const ribbon = this.addRibbonIcon('message-square-plus', 'Team-Kommentar einfügen', () => {
            void this.insertInActiveView();
        });
        ribbon?.setAttribute?.('aria-label', 'Team-Kommentar einfügen');

        this.addCommand({
            id: 'insert-comment',
            name: 'Kommentar einfügen',
            icon: 'message-square-plus',
            editorCheckCallback: (checking, editor, ctx) => {
                const view = ctx instanceof MarkdownView ? ctx : this.app.workspace.getActiveViewOfType(MarkdownView);
                if (!view || view.getMode?.() === 'preview') return false;
                if (!checking) void this.insertComment(editor);
                return true;
            }
        });

        const refresh = () => this.refreshViews();
        this.registerEvent(this.app.workspace.on('layout-change', refresh));
        this.registerEvent(this.app.workspace.on('file-open', refresh));
        this.registerEvent(this.app.workspace.on('active-leaf-change', refresh));
        this.app.workspace.onLayoutReady(refresh);
    }

    async insertInActiveView() {
        const view = this.app.workspace.getActiveViewOfType(MarkdownView);
        if (!view?.file) {
            new Notice('Bitte zuerst eine Markdown-Notiz öffnen.');
            return;
        }
        if (view.getMode?.() === 'preview' && typeof view.setState === 'function') {
            await view.setState({ ...view.getState(), mode: 'source' }, { history: false });
        }
        if (!view.editor) {
            new Notice('Bitte in den Bearbeitungsmodus wechseln, um einen Kommentar einzufügen.');
            return;
        }
        await this.insertComment(view.editor);
    }

    // Niemals Autor oder Einstellungen in data.json schreiben (würde geräteübergreifend synchronisiert).
    async saveData() {
        return;
    }

    refreshViews() {
        for (const leaf of this.app.workspace.getLeavesOfType('markdown')) {
            const view = leaf.view;
            if (!(view instanceof MarkdownView)) continue;
            let action = this.actions.get(view);
            if (!action) {
                action = view.addAction('message-square-plus', 'Kommentar einfügen', () => {
                    if (view.getMode?.() === 'preview' || !view.editor) return;
                    void this.insertComment(view.editor);
                });
                action.addClass('tk-header-action');
                this.actions.set(view, action);
                this.register(() => action.remove());
            }
            const editing = view.getMode?.() !== 'preview';
            if (typeof action.toggle === 'function') action.toggle(editing);
        }
    }

    async ensureAuthor(authors = AUTHORS) {
        if (!authors.length) return '';
        if (authors.length === 1) return authors[0];
        const direct = detectAuthorSync(this.app, readOsUsername(), authors);
        if (direct) return direct;
        return new Promise(resolve => new AuthorSelectModal(this.app, authors, resolve).open());
    }

    async insertComment(editor) {
        const cfg = await readBrainConfig(this.app);
        const timestamp = formatTimestamp(new Date(), TIME_ZONE);
        let author = '';
        let personPage = '';
        if (cfg.modus !== 'solo' && cfg.autoren.length) {
            author = await this.ensureAuthor(cfg.autoren);
            if (!author) return;
            personPage = resolvePersonPage(this.app, author);
        }
        const docText = editor.getValue();
        const fromOffset = editor.posToOffset(editor.getCursor('from'));
        const toOffset = editor.posToOffset(editor.getCursor('to'));
        const edit = buildCommentEdit(docText, fromOffset, toOffset, personPage, author, timestamp);
        editor.replaceRange(edit.insert, editor.offsetToPos(edit.from), editor.offsetToPos(edit.to));
        editor.setCursor(editor.offsetToPos(edit.cursorOffset));
        editor.focus?.();
    }
};

module.exports.internals = {
    STORAGE_KEY,
    TIME_ZONE,
    BRAIN_CONFIG_PATH,
    AUTHORS,
    AKTEURE_FOLDER,
    PERSON_FALLBACKS,
    readBrainConfig,
    mapOsUsername,
    getStoredAuthor,
    saveStoredAuthor,
    detectAuthorSync,
    resolvePersonPage,
    formatTimestamp,
    buildCommentEdit
};
