const { Plugin, PluginSettingTab, Setting, Modal, Notice, TFile, normalizePath, getIcon, setIcon } = require('obsidian');

const TEMPLATER_ID = 'templater-obsidian';
const DEFAULT_SETTINGS = {
    timeZone: 'Europe/Berlin',
    buttons: [
        { id: 'meeting', type: 'template', name: 'Neues Meeting', icon: 'users', template: '9 ⚙️ System/Templates/Meeting.md' },
        { id: 'notiz', type: 'template', name: 'Neue Notiz', icon: 'file-plus', template: '9 ⚙️ System/Templates/Note.md' },
            ]
};

function copySettings(settings) {
    return { timeZone: settings.timeZone, buttons: settings.buttons.map(button => ({ ...button })) };
}

function dateParts(timeZone) {
    return Object.fromEntries(new Intl.DateTimeFormat('en-GB', {
        timeZone: timeZone || undefined, year: 'numeric', month: '2-digit',
        day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
    }).formatToParts(new Date()).map(part => [part.type, part.value]));
}

function validTimeZone(value) {
    if (typeof value !== 'string' || value !== value.trim()) return false;
    if (!value) return true;
    try {
        new Intl.DateTimeFormat('en-GB', { timeZone: value });
        return true;
    } catch {
        return false;
    }
}

function validButton(button) {
    return button && typeof button.id === 'string' && button.id.trim()
        && typeof button.name === 'string' && button.name.trim()
        && typeof button.icon === 'string' && button.icon.trim()
        && button.type === 'template'
        && typeof button.template === 'string' && button.template.endsWith('.md');
}

function normalizeSettings(raw) {
    const defaults = copySettings(DEFAULT_SETTINGS);
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
        return { settings: defaults, rejected: false, migrated: false };
    }
    if ('buttons' in raw && !Array.isArray(raw.buttons)) {
        return { settings: defaults, rejected: true, migrated: false };
    }
    const storedButtons = raw.buttons ?? defaults.buttons;
    const buttons = storedButtons.filter(button => button?.type !== 'daily');
    const migrated = buttons.length !== storedButtons.length;
    if (buttons.some(button => !validButton(button)) || new Set(buttons.map(button => button.id)).size !== buttons.length) {
        return { settings: defaults, rejected: true, migrated: false };
    }
    const timeZone = raw.timeZone ?? defaults.timeZone;
    return {
        settings: { timeZone: validTimeZone(timeZone) ? timeZone : defaults.timeZone, buttons: buttons.map(button => ({ ...button })) },
        rejected: !validTimeZone(timeZone),
        migrated
    };
}

class ButtonEditorModal extends Modal {
    constructor(app, plugin, tab, button, isNew) {
        super(app);
        this.plugin = plugin;
        this.tab = tab;
        this.draft = { ...button };
        this.isNew = isNew;
    }

    onOpen() {
        this.render();
    }

    render() {
        this.titleEl.setText(this.isNew ? 'Button hinzufügen' : 'Button bearbeiten');
        this.contentEl.empty();
        this.contentEl.addClass('nnb-editor');

        this.textSetting('Name', 'So heißt der Button in der Seitenleiste.', 'name');
        this.textSetting('Icon', 'Lucide-Name, z. B. users, file-plus oder lightbulb.', 'icon');

        const templates = this.plugin.getTemplates();
        const counts = new Map();
        for (const file of templates) counts.set(file.basename, (counts.get(file.basename) ?? 0) + 1);
        new Setting(this.contentEl).setName('Vorlage')
            .setDesc('Die Vorlage bestimmt Inhalt und Zielordner.')
            .addDropdown(dropdown => {
                dropdown.addOption('', 'Vorlage auswählen');
                for (const file of templates) {
                    dropdown.addOption(file.path, counts.get(file.basename) > 1 ? file.path : file.basename);
                }
                if (this.draft.template && !templates.some(file => file.path === this.draft.template)) {
                    dropdown.addOption(this.draft.template, `Nicht gefunden: ${this.draft.template}`);
                }
                dropdown.setValue(this.draft.template).onChange(value => { this.draft.template = value; });
            });

        this.errorEl = this.contentEl.createDiv({ cls: 'nnb-error' });
        new Setting(this.contentEl)
            .addButton(control => control.setButtonText('Abbrechen').onClick(() => this.close()))
            .addButton(control => control.setButtonText('Speichern').setCta().onClick(() => void this.save()));
    }

    textSetting(name, description, key) {
        new Setting(this.contentEl).setName(name).setDesc(description).addText(text => {
            text.setValue(this.draft[key] ?? '').onChange(value => { this.draft[key] = value; });
        });
    }

    async save() {
        this.draft.name = this.draft.name.trim();
        this.draft.icon = this.draft.icon.trim();
        let problem = '';
        if (!this.draft.name) problem = 'Bitte einen Namen eingeben.';
        else if (!getIcon(this.draft.icon)) problem = 'Dieses Icon wurde nicht gefunden. Bitte einen gültigen Lucide-Namen eingeben.';
        else if (!this.plugin.getTemplates().some(file => file.path === this.draft.template)) {
            problem = 'Bitte eine vorhandene Vorlage aus dem Templater-Vorlagenordner auswählen.';
        }
        if (problem) {
            this.errorEl.setText(problem);
            return;
        }
        const saved = await this.plugin.changeSettings(settings => {
            const index = settings.buttons.findIndex(button => button.id === this.draft.id);
            if (index < 0) settings.buttons.push({ ...this.draft });
            else settings.buttons[index] = { ...this.draft };
        });
        if (!saved) {
            this.errorEl.setText('Die Einstellungen konnten nicht gespeichert werden.');
            return;
        }
        this.close();
        this.tab.display();
    }
}

class NoteButtonSettingTab extends PluginSettingTab {
    constructor(app, plugin) {
        super(app, plugin);
        this.plugin = plugin;
        this.advancedOpen = false;
    }

    display() {
        const { containerEl } = this;
        containerEl.empty();
        containerEl.createEl('p', {
            cls: 'nnb-intro',
            text: 'Ein Klick startet die ausgewählte Templater-Vorlage. Verwende nur vertrauenswürdige Vorlagen und Skripte.'
        });

        const list = containerEl.createDiv({ cls: 'nnb-button-list' });
        if (!this.plugin.settings.buttons.length) list.createEl('p', { text: 'Noch keine Buttons eingerichtet.' });
        this.plugin.settings.buttons.forEach((button, index) => this.renderButton(list, button, index));

        new Setting(containerEl).addButton(control => control.setButtonText('Button hinzufügen').setCta().onClick(() => {
            let id = `button-${Date.now().toString(36)}`;
            while (this.plugin.settings.buttons.some(button => button.id === id)) id += '-1';
            new ButtonEditorModal(this.app, this.plugin, this, {
                id, type: 'template', name: '', icon: 'file-plus', template: ''
            }, true).open();
        }));

        const advanced = containerEl.createEl('details', { cls: 'nnb-advanced' });
        advanced.open = this.advancedOpen;
        advanced.createEl('summary', { text: 'Erweiterte Einstellungen' });
        advanced.addEventListener('toggle', () => { this.advancedOpen = advanced.open; });
        const timezone = new Setting(advanced).setName('Zeitzone')
            .setDesc('Für Datum und Uhrzeit in Dateinamen. Leer: Zeitzone des Geräts.');
        const error = timezone.descEl.createDiv({ cls: 'nnb-error' });
        timezone.addText(text => {
            text.setValue(this.plugin.settings.timeZone);
            text.inputEl.addEventListener('change', () => {
                const value = text.inputEl.value;
                if (!validTimeZone(value)) {
                    error.setText('Ungültige Zeitzone, z. B. Europe/Berlin. Nicht gespeichert.');
                    return;
                }
                error.setText('');
                void this.plugin.changeSettings(settings => { settings.timeZone = value; }, false);
            });
        });
    }

    renderButton(container, button, index) {
        const template = this.plugin.getTemplates().find(file => file.path === button.template);
        const description = `Vorlage · ${template ? template.basename : 'nicht gefunden'}`;
        const row = new Setting(container).setDesc(description);
        row.nameEl.empty();
        const name = row.nameEl.createSpan({ cls: 'nnb-button-name' });
        const icon = name.createSpan({ cls: 'nnb-button-icon' });
        setIcon(icon, getIcon(button.icon) ? button.icon : 'file-plus');
        name.createSpan({ text: button.name });
        row.addExtraButton(control => control.setIcon('pencil').setTooltip('Bearbeiten')
            .onClick(() => new ButtonEditorModal(this.app, this.plugin, this, button, false).open()));
        row.addExtraButton(control => control.setIcon('arrow-up').setTooltip('Nach oben')
            .onClick(() => void this.moveButton(index, -1)));
        row.addExtraButton(control => control.setIcon('arrow-down').setTooltip('Nach unten')
            .onClick(() => void this.moveButton(index, 1)));
        row.addExtraButton(control => control.setIcon('trash').setTooltip('Entfernen')
            .onClick(() => this.confirmRemove(button)));
    }

    async moveButton(index, direction) {
        const target = index + direction;
        if (target < 0 || target >= this.plugin.settings.buttons.length) return;
        const saved = await this.plugin.changeSettings(settings => {
            [settings.buttons[index], settings.buttons[target]] = [settings.buttons[target], settings.buttons[index]];
        });
        if (saved) this.display();
    }

    confirmRemove(button) {
        const modal = new Modal(this.app);
        modal.titleEl.setText('Button entfernen?');
        modal.contentEl.createEl('p', { text: `„${button.name}“ wird aus der Seitenleiste entfernt. Die Vorlage und vorhandene Notizen bleiben erhalten.` });
        new Setting(modal.contentEl)
            .addButton(control => control.setButtonText('Abbrechen').onClick(() => modal.close()))
            .addButton(control => control.setButtonText('Entfernen').setWarning().onClick(async () => {
                const saved = await this.plugin.changeSettings(settings => {
                    settings.buttons = settings.buttons.filter(item => item.id !== button.id);
                });
                if (saved) {
                    modal.close();
                    this.display();
                }
            }));
        modal.open();
    }
}

module.exports = class NotizStarter extends Plugin {
    async onload() {
        this.settings = copySettings(DEFAULT_SETTINGS);
        this.ribbonButtons = [];
        this.commandIds = [];
        this.busy = false;
        this.saveQueue = Promise.resolve();
        let rejected = false;
        let migrated = false;
        try {
            ({ settings: this.settings, rejected, migrated } = normalizeSettings(await this.loadData()));
            if (migrated && !rejected) await this.saveData(copySettings(this.settings));
        } catch (error) {
            new Notice(`Einstellungen konnten nicht gelesen oder aktualisiert werden: ${error instanceof Error ? error.message : String(error)}`);
        }
        if (rejected) new Notice('Ungültige Einstellungen erkannt. Die betroffenen Werte wurden auf Standardwerte gesetzt.');
        this.addSettingTab(new NoteButtonSettingTab(this.app, this));
        this.renderRibbonButtons();
    }

    getTemplates() {
        const templater = this.app.plugins.plugins?.[TEMPLATER_ID];
        const folder = templater?.settings?.templates_folder;
        if (typeof folder !== 'string' || !folder.trim()) return [];
        const root = normalizePath(folder);
        return this.app.vault.getMarkdownFiles()
            .filter(file => file.path.startsWith(root + '/'))
            .sort((a, b) => a.path.localeCompare(b.path));
    }

    changeSettings(change, rebuild = true) {
        const previous = this.settings;
        const next = copySettings(this.settings);
        change(next);
        this.settings = next;
        const data = copySettings(next);
        if (rebuild) this.renderRibbonButtons();
        const save = this.saveQueue.then(() => this.saveData(data));
        this.saveQueue = save.catch(error => {
            if (this.settings === next) {
                this.settings = previous;
                if (rebuild) this.renderRibbonButtons();
            }
            new Notice(`Einstellungen konnten nicht gespeichert werden: ${error instanceof Error ? error.message : String(error)}`);
        });
        return save.then(() => true, () => false);
    }

    renderRibbonButtons() {
        for (const element of this.ribbonButtons) element.remove();
        for (const id of this.commandIds) this.removeCommand(id);
        this.ribbonButtons = [];
        this.commandIds = [];
        for (const button of this.settings.buttons) {
            const icon = getIcon(button.icon) ? button.icon : 'file-plus';
            if (icon !== button.icon) new Notice(`Icon „${button.icon}“ für „${button.name}“ nicht gefunden. Es wird ein Ersatzsymbol angezeigt.`);
            const start = () => void this.activateButton(button.id);
            const element = this.addRibbonIcon(icon, button.name, start);
            element.setAttribute('aria-label', button.name);
            this.ribbonButtons.push(element);
            this.addCommand({ id: button.id, name: button.name, icon, callback: start });
            this.commandIds.push(button.id);
        }
    }

    async activateButton(id) {
        if (this.busy) return;
        const button = this.settings.buttons.find(item => item.id === id);
        if (!button) return;
        this.busy = true;
        try {
            const templater = this.app.plugins.plugins?.[TEMPLATER_ID]?.templater;
            if (typeof templater?.create_new_note_from_template !== 'function') {
                new Notice('Bitte Templater aktivieren und eine kompatible Version sicherstellen.');
                return;
            }
            const template = this.app.vault.getAbstractFileByPath(button.template);
            if (!(template instanceof TFile) || !this.getTemplates().some(file => file.path === template.path)) {
                new Notice(`Vorlage nicht gefunden oder außerhalb des Templater-Vorlagenordners: ${button.template || '(keine ausgewählt)'}`);
                return;
            }

            const parts = dateParts(this.settings.timeZone);
            const seed = `${parts.year}-${parts.month}-${parts.day}_${parts.hour}-${parts.minute}-${parts.second}`;
            const created = await templater.create_new_note_from_template(template, '', seed, true);
            if (!created) new Notice('Templater hat keine Notiz erstellt. Bitte Vorlage und Templater-Meldungen prüfen.');
        } catch (error) {
            new Notice(`Notiz konnte nicht erstellt werden: ${error instanceof Error ? error.message : String(error)}`);
        } finally {
            this.busy = false;
        }
    }
};
