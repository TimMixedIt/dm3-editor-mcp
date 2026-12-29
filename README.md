# DM3 Editor MCP

**Inoffizieller MCP-Server für Showfiles des Yamaha DM3 (offline).**

Du gibst einem MCP-fähigen Assistenten deine Input-Liste, er ändert eine `.dm3f`-Datei, und du öffnest sie im DM3 Editor. Das Projekt stammt nicht von Yamaha. Prüfe jede erzeugte Datei im Editor, bevor du sie am Pult lädst.

## Stand (0.2.0)

Für die 16 Input-Kanäle des aktuellen Speichers. Geprüft mit DM3 Editor 3.1.0 (macOS): erzeugte Dateien geladen, zurückgespeichert und feldweise verglichen.

| Bereich | Parameter |
| --- | --- |
| Kanal | `name`, `color`, `icon`, `fader` (dB oder "off"), `on`, `pan` (-63 bis 63), `input_patch` (1–16, 0 = ungepatcht) |
| Eingang | `phase`, `digital_gain` (±24 dB) |
| Head-Amp je Eingang | `gain` (0–64 dB), `phantom` (+48V) |
| EQ | `eq_on`, `hpf_on`, `hpf_freq`, `eq_{low,lowmid,highmid,high}_{freq,gain,q}` |
| Gate | `gate_on`, `gate_threshold`, `gate_range`, `gate_attack`, `gate_hold`, `gate_decay` |
| Kompressor | `comp_on`, `comp_threshold`, `comp_ratio`, `comp_attack`, `comp_release`, `comp_gain` |

Werte sind in dB, Hz und ms. Bei Zeiten und Frequenzen kann die Anzeige des Editors leicht abweichen (100 ms Hold erscheint als 99 ms). Die Icon-Namen stammen aus den Werksdateien, die ersten 15 sind im Editor angesehen.

Nicht geprüft: die Wirkung an einem echten Pult. Noch nicht enthalten: Busse und Sends, DCAs und Mute-Gruppen, FX, Szenen, Dante, Stereo-Eingänge.

## Werkzeuge

`open_show`, `get_parameters`, `get_channels`, `set_channels`, `set_inputs` (beide mit Vorschau), `save_show_as`. Die Quelldatei bleibt unverändert, vorhandene Dateien werden nicht überschrieben, neben jeder neuen Datei liegt `<datei>.audit.json`.

## Einrichten

Voraussetzung: [uv](https://docs.astral.sh/uv/) und Git mit Zugriff auf dieses Repo.

```bash
claude mcp add dm3-editor -- uvx --from git+https://github.com/TimMixedIt/dm3-editor-mcp dm3-editor-mcp
```

## Lizenz

[MIT](LICENSE). Der MBDF-Parser stammt aus [dm-editor-mcp](https://github.com/TimMixedIt/dm-editor-mcp) und ist von Michael Lewis' `show-file-skills` abgeleitet ([MIT](LICENSES/show-file-skills-MIT.txt)).
