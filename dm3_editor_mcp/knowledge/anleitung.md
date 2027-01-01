# Show aus einer Input-Liste bauen (DM3)

Ziel: Eine Datei, die der Engineer nur noch am Pult gainen und am Soundcheck feinjustieren muss. Alles, was offline entsteht, sind Startwerte.

## Ablauf

1. **Ausgangsdatei.** Der Engineer liefert eine `.dm3f` aus seinem DM3 Editor. Für eine neue Show: dort "Initialize Memory", dann "Save As". `open_show` öffnet sie, sie wird nie geändert.
2. **Input-Liste lesen** und Kanäle gruppieren (Drums, Bass, Gitarren, Keys, Vocals, Sonstiges). Passt sie in 16 Kanäle und den Stereo-Eingang? Wenn nicht, sofort sagen.
3. **Fragen, nicht raten.** Fragen aus `fragenkatalog`, höchstens vier pro Runde, Empfehlung zuerst, nur was die Show ändert.
4. **Bauen in dieser Reihenfolge**, nach jedem Block die `differences` ansehen (`preview=true` zum Prüfen vorab):
   1. `set_bus_setup` (Stereo/Mono, Sendepunkt, Fixed, Pan Link). Immer zuerst: Koppeln kopiert den linken Bus auf den rechten, Fixed setzt Send-Pegel zurück.
   2. `set_channel_link` für Stereopaare (OH, Keys). Vor dem Processing: beim Koppeln übernimmt der zweite Kanal die Werte des ersten.
   3. `set_channels`: Name, Farbe, Icon, Input-Patch, Pan, Mute-Gruppen.
   4. `set_inputs`: +48V (Gain nur, wenn der Engineer Werte nennt).
   5. `set_channels`: HPF, EQ, Gate, Kompressor (Werte aus `startwerte`).
   6. `set_buses`: Monitor-Mixe benennen, FX-Typen und Regler, FX-Returns benennen und pannen.
   7. `set_channels`: Sends (Monitor-Sends `send_mixN_pre = true`, FX-Sends Post).
   8. `set_outputs`, nur wenn die Ausgänge vom Grundzustand abweichen (Omni 1-6 = Mix 1-6, Omni 7/8 = Stereo L/R).
   9. `store_scene` ganz am Ende, z. B. B01 "Basis". Die Szene enthält den Stand zu diesem Zeitpunkt.
5. `save_show_as` in eine neue Datei.
6. **Zusammenfassung:** was gesetzt ist, was Startwerte sind, was offen ist, Abweichungen vom Wunsch. Der Engineer prüft die Datei im Editor, bevor sie ans Pult geht.

## Feste Regeln

- Input-Patch nicht anfassen, wenn der Engineer selbst patcht.
- Input-Fader auf `off` lassen, Busfader auf 0 dB.
- +48V nur bei Quellen, die es brauchen (Kondensatormikrofone, aktive DI). Unklar heißt fragen.
- Gain, Thresholds und Monitorpegel kann offline niemand wissen. Das immer dazusagen.
- Namen kurz und in ASCII (keine Umlaute).

## Was der DM3 nicht hat oder der Server noch nicht kann

- Keine DCAs. Gruppen über `mute_group1…6` und, wenn gewünscht, einen Mix als Subgruppe.
- Nur zwei FX-Einheiten (FX1, FX2), ihre Returns sind `fx_return` 1/2 (FX1 L/R) und 3/4 (FX2 L/R).
- Graphic EQ: höchstens 15 Bänder ungleich 0 dB je Bus.
- Input-Patch: Rückwand 1–16 als Zahl, sonst `dante1`…`dante16`, `usb1`…`usb18`, `pb_l`/`pb_r` (Playback), `fx1_l`…`fx2_r` (FX-Ausgänge). Gain und +48V (`set_inputs`) gibt es nur für die Rückwand-Eingänge.
- Custom Fader (`set_custom_faders`): 2 Banks mit je 8 Fadern, z. B. die wichtigsten Kanäle und die Monitor-Mixe. Belegung vorher erfragen.
- User Keys (`set_user_keys`, 6 Tasten): üblich sind Tap Tempo, Mute-Gruppen und Sends on Fader auf die Monitor-Mixe. Belegung vorher erfragen.
- Delay-Tempo lässt sich nicht setzen. Mit `sync` das Tempo am Pult tippen.
- Inserts gehen nur nach außen (Dante oder USB, keine analogen Buchsen): Send mit `set_outputs` (`insert_ch1` …), Return mit `insert_return` am Kanal oder Bus, dann `insert_on`. Vorher fragen, welches Gerät an welchem Port hängt. Ein belegter Ausgang verliert seine bisherige Quelle.
- Cue und Monitor (`set_monitor`): Cue-Modus, PFL/AFL, Trims, Monitor-Quellen und -Pegel, Delay. Nur ändern, wenn gewünscht; der Monitorpegel ist offline nicht abschätzbar.
- Automixer (`automix_on`, nur Kanäle 1-8): für Sprachrunden mit mehreren offenen Mikros. Vorher fragen, ob er an sein soll.
- Noch nicht enthalten: Dante-Einrichtung (im Offline-Editor gesperrt), Oszillator. Als offen melden, nicht nachbauen.
