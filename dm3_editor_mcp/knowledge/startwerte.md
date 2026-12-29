# Startwerte

Offline gebaut, alles am Soundcheck nachstellen. HPF in Hz, EQ als Frequenz und dB, Kompressor als Threshold und Ratio. Aus dem DM7-Vorgehen des Projektbesitzers übernommen und auf die Dynamik des DM3 (ein Gate, ein Kompressor) vereinfacht.

| Quelle | HPF | EQ | Gate | Kompressor |
|---|---|---|---|---|
| Kick | 35 | 60 +3, 355 -4, 3500 +3 | -30 | -14, 5:1 |
| Snare Top | 95 | 190 +2, 460 -3, 5000 +3 | -32 | -12, 4:1, +1,5 dB |
| Snare Bottom (Phase drehen) | 180 | 6000 +2 | -32 | -10, 5:1 |
| HiHat | 230 | - | aus | aus |
| Toms | 65-70 | 400 -4, 3500 +2 | -34 | -9, 5:1 |
| Overheads | 145 | 430 -2, 10000 +2 | aus | aus |
| Bass | 35 | 77 +2, 260 -2, 820 +1,5 | aus | -10, 4:1, +2 dB |
| E-Gitarre | 100 | 430 -2, 3500 -2 | aus | -8, 5:1 |
| Keys | 60 | 315 -2 | aus | aus |
| Lead Vocal | 100 | 315 -3, 2900 +2, 10000 +2 | aus | -11, 2:1, +2 dB |
| Backing Vocals | 120 | 315 -3, 2900 +1,5, 10000 +2 | aus | -12, 5:1 |
| Talkback (nicht auf Stereo) | 120 | - | aus | aus |

FX: FX1 `RevHDPlate` für Vocals (Lead -14 dB, Backings -18 dB). FX2 `MonoDelay` 1/4 für die Lead-Stimme (-18 dB) oder ein `R3Room` für Drums (Snare -14, Toms -18, Kick -22 dB).
