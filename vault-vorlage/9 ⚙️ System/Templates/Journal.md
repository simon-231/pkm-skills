<%*
if (tp.config.target_file.parent === tp.app.vault.getRoot() && !tp.file.content.trim()) {
    const dailyFolder = tp.date.now("[1 📥 Eingang/]YYYY/MM/YYYY-MM-DD");
    const destination = tp.app.vault.getAvailablePath(dailyFolder + "/" + tp.config.target_file.basename, "md");
    await tp.file.move(destination.slice(0, -3));
}
let noteTitle = tp.config.target_file.basename;
const noteDate = moment(noteTitle.slice(0, 10), "YYYY-MM-DD", true).isValid() ? noteTitle.slice(0, 10) : tp.date.now("YYYY-MM-DD");
const targetBase = `${noteDate} Journal`;
if (noteTitle !== targetBase) {
    const folder = tp.file.folder(true);
    const targetPath = (folder ? folder + "/" : "") + targetBase + ".md";
    if (!await tp.file.exists(targetPath)) {
        await tp.file.rename(targetBase);
        noteTitle = targetBase;
    }
}
-%>
---
type: journal
created: "<% new Date().toISOString() %>"
updated:
  - "[[<% tp.date.now("YYYY-MM-DD") %>]]"
date: <% noteDate %>
---
# 📔 Journal – <% moment(noteDate, "YYYY-MM-DD").locale("de").format("DD.MM.YYYY (dddd)") %>

<% tp.file.cursor() %>
