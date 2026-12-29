# DM3 Editor MCP

Offline-Bearbeitung von DM3-Showfiles (`.dm3f`). Vorbild: dm-editor-mcp. Referenz: DM3 Editor 3.1.0.

## Befehle

```bash
python -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -B -m unittest discover -s tests
```

Die Tests brauchen `fixtures/local/01-init.dm3f` (im Editor: Initialize Memory, Save As). Ohne die Datei werden sie übersprungen, das zählt nicht als bestanden.

## Regeln

- Quelldatei nie ändern, nur als neue Datei speichern. Nur offline.
- Keine geratenen Feldwerte. Neue Schreibfunktion gilt erst nach Editor-Roundtrip (laden, speichern, Feldvergleich).
- Werksdateien und Deskriptoren aus der Editor-App sind Yamaha-Material und werden nicht committet.
- `Current/CurrentBackupFile.bup` und `.bup.old` bekommen dieselben Werte.
