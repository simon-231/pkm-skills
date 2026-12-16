<%*
// Templater creates notes in the vault root unless a folder was selected.
if (tp.config.target_file.parent === tp.app.vault.getRoot() && !tp.file.content.trim()) {
    const dailyFolder = tp.date.now("[1 📥 Eingang/]YYYY/MM/YYYY-MM-DD");
    const destination = tp.app.vault.getAvailablePath(dailyFolder + "/" + tp.config.target_file.basename, "md");
    await tp.file.move(destination.slice(0, -3));
}
let noteTitle = tp.config.target_file.basename;
const originalDate = moment(noteTitle.slice(0, 10), "YYYY-MM-DD", true);
const noteDate = originalDate.isValid() ? originalDate.format("YYYY-MM-DD") : tp.date.now("YYYY-MM-DD");
const answer = await tp.system.prompt("Thema (optional; leer lassen oder abbrechen behält den Dateinamen)", "", false);
if (answer && answer.trim()) {
    const topic = answer.trim();
    if (/[\\/:*?"<>|\[\]#^\u0000-\u001f]/.test(topic) || /[. ]$/.test(topic)) {
        new Notice("Der Titel enthält ungeeignete Zeichen. Der bisherige Dateiname bleibt erhalten.");
    } else {
        const base = noteDate + " " + topic;
        let candidate = base;
        let suffix = 2;
        const folder = tp.file.folder(true);
        const path = name => (folder ? folder + "/" : "") + name + ".md";
        while (candidate !== tp.file.title && await tp.file.exists(path(candidate))) {
            candidate = base + " (" + suffix++ + ")";
        }
        if (candidate !== tp.file.title) await tp.file.rename(candidate);
        noteTitle = candidate;
    }
}
-%>
---
type: meeting
created: <% tp.date.now("YYYY-MM-DD") %>
updated:
  - "[[<% tp.date.now("YYYY-MM-DD") %>]]"
date: <% noteDate %>
---
# 💬 <% noteTitle %>

## 📋 Vorbereitung

<% tp.file.cursor() %>

## 📝 Notizen

## ✅ Entscheidungen

## 👣 Nächste Schritte
