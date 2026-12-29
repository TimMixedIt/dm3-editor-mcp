# DM3 Editor MCP

**Inoffizieller MCP-Server für Showfiles des Yamaha DM3 (offline).**

Du gibst einem MCP-fähigen Assistenten deine Input-Liste, er ändert eine `.dm3f`-Datei, und du öffnest sie im DM3 Editor. Das Projekt stammt nicht von Yamaha. Prüfe jede erzeugte Datei im Editor, bevor du sie am Pult lädst.

## Stand (0.1.0)

Für die 16 Input-Kanäle des aktuellen Speichers. Geprüft mit DM3 Editor 3.1.0 (macOS): erzeugte Datei geladen, zurückgespeichert, Mixing-Werte unverändert.

| Einstellung | Werte |
| --- | --- |
| `name` | bis 64 ASCII-Zeichen |
| `color` | Blue, Orange, Yellow, Purple, SkyBlue, Pink, Red, Green, Off |
| `fader` | 0,01 dB, -13800 bis 1000, -32768 = aus |
| `on` | true / false |
| `input_patch` | Rückseiten-Eingang 1–16, 0 = ungepatcht |
| `icon` | nur Blank und DynamicMic, weitere folgen |

Nicht geprüft: die Wirkung an einem echten Pult. Noch nicht enthalten: Gain, +48V, EQ, Dynamics, Busse, DCAs, FX, Szenen, Dante.

## Werkzeuge

`open_show`, `get_channels`, `set_channels` (mit Vorschau), `save_show_as`. Die Quelldatei bleibt unverändert, vorhandene Dateien werden nicht überschrieben, neben jeder neuen Datei liegt `<datei>.audit.json`.

## Einrichten

Voraussetzung: [uv](https://docs.astral.sh/uv/) und Git mit Zugriff auf dieses Repo.

```bash
claude mcp add dm3-editor -- uvx --from git+https://github.com/TimMixedIt/dm3-editor-mcp dm3-editor-mcp
```

## Lizenz

[MIT](LICENSE). Der MBDF-Parser stammt aus [dm-editor-mcp](https://github.com/TimMixedIt/dm-editor-mcp) und ist von Michael Lewis' `show-file-skills` abgeleitet ([MIT](LICENSES/show-file-skills-MIT.txt)).
