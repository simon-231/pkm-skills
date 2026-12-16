<%*
// Templater creates notes in the vault root unless a folder was selected.
if (tp.config.target_file.parent === tp.app.vault.getRoot() && !tp.file.content.trim()) {
    const dailyFolder = tp.date.now("[1 📥 Eingang/]YYYY/MM/YYYY-MM-DD");
    const destination = tp.app.vault.getAvailablePath(dailyFolder + "/" + tp.config.target_file.basename, "md");
    await tp.file.move(destination.slice(0, -3));
}
let noteTitle = tp.config.target_file.basename;
const noteDate = moment(noteTitle.slice(0, 10), "YYYY-MM-DD", true).isValid() ? noteTitle.slice(0, 10) : tp.date.now("YYYY-MM-DD");
if (noteTitle !== noteDate && (/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?: \d+)?$/.test(noteTitle) || noteTitle.startsWith("Untitled"))) {
    const folder = tp.file.folder(true);
    const targetPath = (folder ? folder + "/" : "") + noteDate + ".md";
    if (!await tp.file.exists(targetPath)) {
        await tp.file.rename(noteDate);
        noteTitle = noteDate;
    }
}
-%>
---
type: daily
created: <% tp.date.now("YYYY-MM-DD") %>
updated:
  - "[[<% tp.date.now("YYYY-MM-DD") %>]]"
date: <% noteDate %>
---
# 🗓️ <% moment(noteDate, "YYYY-MM-DD").locale("de").format("DD.MM.YYYY (dddd)") %>

## 🎯 Ziele und Aufgaben

- [ ] <% tp.file.cursor() %>

## 📝 Kurznotizen

## 📝 Journal

## 📅 Heute erstellte oder aktualisierte Seiten
```query
[created:"[[<% noteDate %>]]"] OR [created:"<% noteDate %>"] OR [updated:"[[<% noteDate %>]]"] OR [updated:"<% noteDate %>"]
```
