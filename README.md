# DM3 Editor MCP

**Inoffizieller MCP-Server für Showfiles des Yamaha DM3 (offline).**

Du gibst einem MCP-fähigen Assistenten deine Input-Liste, er ändert eine `.dm3f`-Datei, und du öffnest sie im DM3 Editor. Das Projekt stammt nicht von Yamaha. Prüfe jede erzeugte Datei im Editor, bevor du sie am Pult lädst.

Für den DM7 bzw. den DM Editor gibt es den Schwester-Server [dm-editor-mcp](https://github.com/TimMixedIt/dm-editor-mcp).

## Stand (0.4.0)

Für den aktuellen Speicher. Geprüft mit DM3 Editor 3.1.0 (macOS): erzeugte Dateien geladen, zurückgespeichert und feldweise verglichen.

| Bereich | Parameter |
| --- | --- |
| Kanal | `name`, `color`, `icon`, `fader` (dB oder "off"), `on`, `pan` (-63 bis 63), `input_patch` (1–16, 0 = ungepatcht) |
| Eingang | `phase`, `digital_gain` (±24 dB) |
| Head-Amp je Eingang | `gain` (0–64 dB), `phantom` (+48V) |
| EQ | `eq_on`, `hpf_on`, `hpf_freq`, `eq_{low,lowmid,highmid,high}_{freq,gain,q}` |
| Gate | `gate_on`, `gate_threshold`, `gate_range`, `gate_attack`, `gate_hold`, `gate_decay` |
| Kompressor | `comp_on`, `comp_threshold`, `comp_ratio`, `comp_attack`, `comp_release`, `comp_gain` |
| Sends | `send_mix1…6`, `send_matrix1…2`, `send_fx1…2` mit `_level`, `_on`, `_pre`, `_pan` (FX ohne Pan) |
| Gruppen und Routing | `mute_group1…6`, `to_stereo` |
| Busse und Returns | Mix, Matrix, Stereo: Name, Farbe, Fader, EQ, Kompressor. FX-Bus, FX-Return, Stereo-Eingang: Name, Farbe, Fader |
| FX 1 und 2 | `bypass`, `mix_balance`, `type` (alle 18 Effekte) und deren Regler (siehe unten); Einstellungen aus einer anderen DM3-Datei übernehmen (`copy_fx`) |

Werte sind in dB, Hz und ms. Bei Zeiten und Frequenzen kann die Anzeige des Editors leicht abweichen (100 ms Hold erscheint als 99 ms). Die Icon-Namen stammen aus den Werksdateien, die ersten 15 sind im Editor angesehen.

### Effekte

`set_buses` mit `target: "fx"` setzt zuerst `type`, dann die Regler. Ein neuer Typ setzt alle Regler auf die Grundwerte des Editors. `get_parameters` listet die Namen und Bereiche unter `fx_types`.

| Typ | Regler |
| --- | --- |
| `RevHDHall`, `RevHDRoom` | `reverb_time`, `room_size`, `initial_delay`, `high_damp`, `high_ratio`, `hpf`, `lpf` |
| `RevHDPlate` | wie oben, `plate_type` statt `room_size` |
| `R3Hall`, `R3Room`, `R3Plate` | `reverb_time`, `initial_delay`, `high_ratio`, `diffusion`, `density`, `hpf`, `lpf`, `reverb_delay`, `er_rev_balance`, `feedback_gain` |
| `MonoDelay`, `PingPongDelay` | `delay`, `feedback_gain`, `high_ratio`, `hpf`, `lpf`, `sync` |
| `StereoDelay` | `delay_l`, `delay_r`, `feedback_gain_l`, `feedback_gain_r`, `high_ratio`, `hpf`, `lpf`, `sync` |
| `DelayLCR` | `delay_l`, `delay_c`, `delay_r`, `delay_fb`, `feedback_gain`, `high_ratio`, `hpf`, `lpf`, `level_l`, `level_c`, `level_r`, `sync` |
| `EarlyRef`, `GateReverb`, `Echo`, `Chorus`, `Flange`, `Symphonic`, `Phaser`, `DualPitch` | nur Typ wählen (Grundwerte), Regler noch nicht |

Delay-Zeiten gelten bei `sync: false`; mit Sync richtet sich das Pult nach Tap Tempo. `er_rev_balance` ist negativ für mehr Early Reflections und positiv für mehr Hall.

Nicht geprüft: die Wirkung an einem echten Pult. Noch nicht enthalten: Regler der übrigen acht Effekte, Delay-Notenwerte, GEQ, Delay, Inserts, Bus Setup, Matrix-Patch, Szenen, Dante. DCA-Gruppen kommen in den Daten des DM3 nicht vor.

## Werkzeuge

`open_show`, `get_parameters`, `get_channels`, `get_buses`, `set_channels`, `set_inputs`, `set_buses` (alle drei mit Vorschau), `copy_fx`, `save_show_as`. Die Quelldatei bleibt unverändert, vorhandene Dateien werden nicht überschrieben, neben jeder neuen Datei liegt `<datei>.audit.json`.

## Einrichten

Voraussetzung: [uv](https://docs.astral.sh/uv/) und Git mit Zugriff auf dieses Repo.

```bash
claude mcp add dm3-editor -- uvx --from git+https://github.com/TimMixedIt/dm3-editor-mcp dm3-editor-mcp
```

## Lizenz

[MIT](LICENSE). Der MBDF-Parser stammt aus [dm-editor-mcp](https://github.com/TimMixedIt/dm-editor-mcp) und ist von Michael Lewis' `show-file-skills` abgeleitet ([MIT](LICENSES/show-file-skills-MIT.txt)).
