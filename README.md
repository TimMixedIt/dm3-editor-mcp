# DM3 Editor MCP

**Inoffizieller MCP-Server für Showfiles des Yamaha DM3 (offline).**

Du gibst einem MCP-fähigen Assistenten deine Input-Liste, er ändert eine `.dm3f`-Datei, und du öffnest sie im DM3 Editor. Das Projekt stammt nicht von Yamaha. Prüfe jede erzeugte Datei im Editor, bevor du sie am Pult lädst.

Für den DM7 bzw. den DM Editor gibt es den Schwester-Server [dm-editor-mcp](https://github.com/TimMixedIt/dm-editor-mcp).

## Stand (0.18.0)

**Noch nichts davon ist an einem echten DM3-Pult getestet, nur im DM3 Editor.**

Geprüft mit DM3 Editor 3.1.0 (macOS): erzeugte Dateien geladen, zurückgespeichert und feldweise verglichen.

| Bereich | Parameter |
| --- | --- |
| Kanal | `name`, `color`, `icon`, `fader` (dB oder "off"), `on`, `pan` (-63 bis 63), `input_patch` (Rückwand 1–16, `dante1…16`, `usb1…18`, `pb_l/r`, `fx1_l`…`fx2_r`, 0 = ungepatcht) |
| Eingang | `phase`, `digital_gain` (±24 dB) |
| Head-Amp je Eingang | `gain` (0–64 dB), `phantom` (+48V) |
| EQ | `eq_on`, `hpf_on`, `hpf_freq`, `eq_{low,lowmid,highmid,high}_{freq,gain,q}` |
| Automixer | Kanäle 1–8: `automix_on`, `automix_group` (a/b), `automix_weight` (−100 bis +15 dB). Gruppen-Bypass über `set_buses` mit `target: "automixer"` |
| Gate | `gate_on`, `gate_threshold`, `gate_range`, `gate_attack`, `gate_hold`, `gate_decay` |
| Kompressor | `comp_on`, `comp_threshold`, `comp_ratio`, `comp_attack`, `comp_release`, `comp_gain` |
| Sends | `send_mix1…6`, `send_matrix1…2`, `send_fx1…2` mit `_level`, `_on`, `_pre`, `_pan` (FX ohne Pan) |
| Gruppen und Routing | `mute_group1…6`, `to_stereo` |
| Busse und Returns | Mix, Matrix, Stereo: Name, Farbe, Fader, EQ, Kompressor. FX-Bus, FX-Return, Stereo-Eingang: Name, Farbe, Fader. FX-Return und Stereo-Eingang auch `input_patch` |
| Output-Patch | Quelle je Ausgang Omni 1–8, Dante 1–16 und USB 1–18 (`set_outputs`): `mix1…6`, `stereo_l/r`, `matrix1/2`, `monitor_l/r`, `cue_l/r`, `osc`, `insert_ch1…16`, `insert_mix1…6`, `insert_stereo_l/r`, `insert_matrix1/2`, `none` |
| Bus Setup | je Paar Mix 1/2, 3/4, 5/6 und Matrix 1/2 (`set_bus_setup`): Stereo oder 2× Mono, Sendepunkt Pre EQ oder Pre Fader, Fixed (nur Mix), Pan Link |
| Graphic EQ | Mix 1–6 und Stereo: `geq_on` und `geq_20` … `geq_20k` (31 Bänder, ±15 dB in 0,5-dB-Schritten, höchstens 15 Bänder ungleich 0) |
| Delay | Eingangskanäle, Mix, Matrix und Stereo: `delay_on`, `delay_ms` (0–1000 ms) |
| Inserts | Eingangskanäle, Mix, Matrix, Stereo: `insert_on`, `insert_point` (`pre_eq`, `pre_fader`, bei Kanälen und Mixen auch `post_on`), `insert_return` (`dante1…16`, `usb1…18`). Der Send wird über den Output-Patch gesetzt |
| Ch Link | Eingangskanäle koppeln und entkoppeln (`set_channel_link`), z. B. für Stereoquellen |
| Custom Fader | Belegung der Banks Custom 1 und 2 (je 8 Fader) und der Main-Fader von Custom 1, Custom 2, Mixer und Remote (`set_custom_faders`) |
| User Keys | Die 6 Tasten (`set_user_keys`): frei, Tap Tempo, Mute-Gruppe, Sends on Fader, Kanal an/aus, Cue, Szene vor/zurück/abrufen, Bookmark. Weitere Funktionen des Editors werden nur als `other` angezeigt |
| Cue und Monitor | Cue-Modus, PFL/Post Pan bzw. PFL/AFL mit Trim, Monitor-Ausgang an/aus und Pegel, Quellen, Mono, Delay, CUE Interruption (`set_monitor`). Gehört zum Pult-Setup, nicht zu Szenen |
| Szenen | Aktuellen Stand als Szene B00–B99 mit Titel und Kommentar ablegen (`store_scene`), Liste lesen (`get_scenes`) |
| FX 1 und 2 | `bypass`, `mix_balance`, `type` (alle 18 Effekte) und deren Regler (siehe unten); Einstellungen aus einer anderen DM3-Datei übernehmen (`copy_fx`) |

Werte sind in dB, Hz und ms. Bei Zeiten und Frequenzen kann die Anzeige des Editors leicht abweichen (100 ms Hold erscheint als 99 ms). Die Icon-Namen stammen aus den Werksdateien, die ersten 15 sind im Editor angesehen.

### Effekte

`set_buses` mit `target: "fx"` setzt zuerst `type`, dann die Regler. Ein neuer Typ setzt alle Regler auf die Grundwerte des Editors. `get_parameters` listet die Namen und Bereiche unter `fx_types`.

| Typ | Regler |
| --- | --- |
| `RevHDHall`, `RevHDRoom` | `reverb_time`, `room_size`, `initial_delay`, `high_damp`, `high_ratio`, `hpf`, `lpf` |
| `RevHDPlate` | wie oben, `plate_type` statt `room_size` |
| `R3Hall`, `R3Room`, `R3Plate` | `reverb_time`, `initial_delay`, `high_ratio`, `diffusion`, `density`, `hpf`, `lpf`, `reverb_delay`, `er_rev_balance`, `feedback_gain` |
| `MonoDelay`, `PingPongDelay` | `delay`, `feedback_gain`, `high_ratio`, `hpf`, `lpf`, `sync`, `note` |
| `StereoDelay` | `delay_l`, `delay_r`, `feedback_gain_l`, `feedback_gain_r`, `high_ratio`, `hpf`, `lpf`, `sync`, `note_l`, `note_r` |
| `DelayLCR` | `delay_l`, `delay_c`, `delay_r`, `delay_fb`, `feedback_gain`, `high_ratio`, `hpf`, `lpf`, `level_l`, `level_c`, `level_r`, `sync`, `note_l`, `note_c`, `note_r`, `note_fb` |
| `Echo` | `delay_l`, `delay_r`, `delay_fb_l`, `delay_fb_r`, `feedback_gain_l`, `feedback_gain_r`, `xfeedback_gain`, `high_ratio`, `hpf`, `lpf`, `sync`, `note_l`, `note_r`, `note_fb_l`, `note_fb_r` |
| `EarlyRef`, `GateReverb` | `er_type` bzw. `gate_type`, `room_size`, `liveness`, `initial_delay`, `diffusion`, `density`, `feedback_gain`, `high_ratio`, `hpf`, `lpf` |
| `Chorus` | `frequency`, `am_depth`, `pm_depth`, `mod_delay`, `sync`, `note` |
| `Flange` | `frequency`, `depth`, `mod_delay`, `feedback_gain`, `sync`, `note` |
| `Symphonic` | `frequency`, `depth`, `mod_delay`, `sync`, `note` |
| `Phaser` | `frequency`, `depth`, `feedback_gain`, `stage`, `hpf`, `lpf`, `sync`, `note` |
| `DualPitch` | `pitch1`, `pitch2`, `fine1`, `fine2`, `level1`, `level2`, `pan1`, `pan2`, `delay1`, `delay2`, `feedback_gain1`, `feedback_gain2`, `sync`, `note1`, `note2` |

Notenwerte heißen `1/4`, `1/8.` (punktiert), `1/8T` (Triole), `2/1` (zwei Ganze) und `none` (----). Bei den Modulationseffekten beginnt die Auswahl bei `1/16T`. Die Bereiche sind die der Editor-Regler, auch wo das Referenzhandbuch andere nennt. `er_rev_balance` ist negativ für mehr Early Reflections und positiv für mehr Hall.

Mit `sync: true` schreibt das Werkzeug nur Schalter und Notenwert. Der Editor rechnet Zeit bzw. Frequenz erst neu, wenn du dort Note oder Tempo anfasst. Das Tempo selbst lässt sich nicht setzen.

Die Tabellen für `frequency` und `mod_delay` sind an Stichproben im Editor abgelesen, nicht Stufe für Stufe.

Beim Bus Setup macht der Server dasselbe wie der Editor: Stereo kopiert den linken Bus und die Sends darauf auf den rechten, spätere Änderungen an einem Bus des Paars gelten für beide (Name, Farbe und Icon ausgenommen). Fixed und zurück setzt die Send-Pegel neu, also zuerst das Bus Setup festlegen, dann Pegel setzen. Delay und Insert-Return der Busse werden beim Koppeln nicht mitkopiert, Insert an/aus und Insert-Punkt schon. Auch die Monitor-Quelle des rechten Busses folgt beim Koppeln dem linken. L und R des Stereo-Busses werden immer gemeinsam gesetzt (außer Name, Farbe, Icon und Matrix-Sends).

Beim Koppeln übernimmt jeder Kanal vom ersten: EQ, HPF, Gate, Kompressor, Kanal an/aus, Delay an/aus (nicht die Zeit), To Stereo, Send an/aus und Pre/Post, Insert an/aus und Insert-Punkt sowie Mute-Gruppen. Spätere Änderungen daran gelten für die ganze Gruppe. Name, Farbe, Icon, Patch, Head Amp, Digital Gain, Phase, Pan, Fader und Send-Pegel bleiben je Kanal.

Alle Änderungen gelten dem aktuellen Stand, bestehende Szenen lassen sich nicht direkt bearbeiten. Mehrere Szenen entstehen nacheinander: einstellen, ablegen, ändern, nächste ablegen. Eine belegte Nummer wird nur mit `overwrite` ersetzt. Titel und Kommentar sind ASCII (keine Umlaute). Jede neue Szene hat 1 s Fade-Zeit und Fading für alle Kanäle an, wie im Editor beim Ablegen beobachtet. Abrufen, Löschen und Sortieren geht im Editor.

Das Patch-Fenster des Editors kennt nur Input- und Output-Patch, beide sind damit abgedeckt (Matrix-Sends und Matrix-Ausgänge eingeschlossen).

Noch nicht enthalten: Oszillator. Die Dante-Einrichtung selbst ist im Offline-Editor gesperrt. DCA-Gruppen kommen in den Daten des DM3 nicht vor.

## Show aus einer Input-Liste

Gib dem Assistenten deine Input-Liste, oder nutze in Clients mit Prompts den Prompt `build_show`. Der Server bringt dafür eine Anleitung mit (`get_build_guide`): Reihenfolge der Schritte, Fragen an dich, Startwerte je Quelle und eine erfundene 16-Kanal-Beispielband als Liste von Werkzeugaufrufen. Die Beispiel-Show wurde im DM3 Editor geladen und gespeichert, Kanäle, Processing, Effekte und Szene kamen unverändert zurück. Die Startwerte sind nicht gehört worden.

## Werkzeuge

`get_build_guide`, `open_show`, `get_parameters`, `get_channels`, `get_buses`, `set_channels`, `set_inputs`, `set_buses`, `set_outputs`, `set_bus_setup`, `set_channel_link`, `set_custom_faders`, `set_user_keys`, `set_monitor` (alle neun mit Vorschau), `copy_fx`, `get_scenes`, `store_scene`, `save_show_as`. Die Quelldatei bleibt unverändert, vorhandene Dateien werden nicht überschrieben, neben jeder neuen Datei liegt `<datei>.audit.json`.

## Einrichten

Voraussetzung: [uv](https://docs.astral.sh/uv/) und Git mit Zugriff auf dieses Repo.

```bash
claude mcp add dm3-editor -- uvx --from git+https://github.com/TimMixedIt/dm3-editor-mcp dm3-editor-mcp
```

## Lizenz

[MIT](LICENSE). Der MBDF-Parser stammt aus [dm-editor-mcp](https://github.com/TimMixedIt/dm-editor-mcp) und ist von Michael Lewis' `show-file-skills` abgeleitet ([MIT](LICENSES/show-file-skills-MIT.txt)).
