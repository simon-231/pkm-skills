<%* const { titel: noteTitle } = await tp.user.neu(tp, { ordner: "[1 📥 Eingang/]YYYY/MM/YYYY-MM-DD", frage: "Worum geht es? (Titel des Eintrags; leer lassen behält den Dateinamen)", datum: true }); -%>
---
type: note
created: "<% new Date().toISOString() %>"
updated:
  - "[[<% tp.date.now("YYYY-MM-DD") %>]]"
summary:
---
# <% noteTitle %>

<% tp.file.cursor() %>
