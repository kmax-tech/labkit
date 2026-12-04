# Plan: Modellpilot — Fehlerklassen im Zustandsmodell, die 20 Varianten erneut, eine Eigenschaft gegen falsche Sperren

**Stand:** 2026-12-04 · Schritt 2 von 7 · arbeitet (gelesen, die 20 Bedingungen stehen unten; am Modell noch nichts geändert)

**Ziel.** Für jede der 20 Bedingungen, deren Entfernung im Modell keine Regel bricht, steht danach entweder ihr nachgewiesener Schutzzweck (welche Fehlerklasse sie abfängt, mit Gegenbeispiel) oder die Aussage „im geprüften Modell redundant“. Dazu eine Eigenschaft, die falsche Sperren findet. An labkits Gates und Prüfungen ändert sich nichts; keine Prüfung wird entfernt.

**Fertig, wenn:** eine Tabelle mit einer Zeile je Bedingung vorliegt (Urteil, Fehlerklasse, Gegenbeispiel oder „keins“, Konfiguration), dazu Modellgrenzen und Ressourcenverbrauch (Zustände, Laufzeit, Speicher je Lauf), als Notiz unter `docs/notes/`; die Rohdaten liegen im Beleg-Repo.

## Auftrag des Autors (2026-12-04, wörtlich)

> Beauftragt ist der begrenzte Modellpilot, ohne Änderungen an labkits Gates. Ergänze zuerst die benannten Fehlerklassen und unterscheide lesbare, beschädigte beziehungsweise fehlende sowie inkompatible Aufzeichnungen. Prüfe danach die 20 Varianten an den kleinen Konfigurationen.
>
> Ergänze im zweiten Schritt eine präzise Eigenschaft gegen falsche Sperren. Nutze dafür die nachgestellten Fälle als Ausgangspunkt.
>
> Ergebnis: je Bedingung der nachgewiesene Schutzzweck oder die Aussage „im geprüften Modell redundant“, einschließlich Modellgrenzen und Ressourcenverbrauch. Keine automatische Entfernung von Prüfungen. Die festgelegten Abbruchgrenzen gelten.

## Wo was liegt

- Modell: `docs/model/AreaLifecycle.tla` (614 Zeilen), Konfigurationen `docs/model/*.cfg`, Bauanleitung `docs/model/README.md` („Build it again“), `just model` (etwa 30 Minuten für alles; für den Piloten einzelne TLC-Läufe, nicht der ganze Bau). Werkzeuge: `~/tools/labkit-model/` (`tla2tools.jar`).
- Die 40 Varianten und ihre Ergebnisse: `~/projects/labkit-evidence/2026-11-28-model-alignment-replay/` (`mutate.py`, `mutate2.py`, `stage2.py`, `results-*.tsv`); Auswertung in `docs/notes/2026-11-28-model-code-alignment.md`, Abschnitt „One condition removed at a time“ (20 brechen keine Regel, fünf Gründe).
- Entwurf des Fehlermodells und Abbruchgrenzen: `TODO.md`, „Vorschläge, die weitere Belege brauchen“, Punkt 5, mit der Ergänzung vom 4.12.
- Die nachgestellten Fälle: `docs/notes/2026-12-04-unreadable-records.md` und `~/projects/labkit-evidence/2026-12-04-unreadable-records-probe/` (`before/`, `after/`).
- Zustandsraum: `docs/notes/2026-11-28-model-state-space.md`.

## Schritte

1. ✓ Lesen: Modell, README, die beiden Notizen, `mutate*.py`; die 20 überlebenden Bedingungen als Liste mit Namen festhalten (in dieser Datei). Eigener Worktree und Zweig `model-faults`; Am Modell auf `main` ändert sich nichts; dieser Plan wird auf `main` nachgezogen, damit eine neue Sitzung ihn dort findet. Worktree: `/Users/max/projects/labkit-model-faults`.
2. → Ausgangswerte messen: `low-2runs` und `high-2runs` unverändert (Zustände, Laufzeit, Speicher, Platte). Das ist der Nenner für die Abbruchgrenze. Dazu jede der 20 Varianten einmal ohne Fehleraktion auf beiden Konfigurationen (siehe „Die 20 Bedingungen“, letzte Spalte): Ohne diesen Lauf lässt sich ein späteres Gegenbeispiel nicht der Fehleraktion zuschreiben.
3. ○ Fehleraktion ins Modell, je Klasse einzeln schaltbar über eine Konstante: ein Artefakt geändert; ein Artefakt gelöscht; die Aufzeichnung eines Laufs in drei Zuständen — lesbar, fehlend oder beschädigt (auch ohne Schemaversion), inkompatibel (andere Schemaversion). Nicht gefälscht werden die historischen Bezugswerte (`rec`, `first`) und die Prüfmechanik. Dazu das Hilfsbit „bleibende Verletzung“ und die Eigenschaft `[](Hold => ~unresolvedViolation)`; ein Fehler, den ein späterer erlaubter Schritt ganz repariert, zählt nicht.
4. ○ Je Fehlerklasse zuerst die Erreichbarkeit zeigen (ein Zustand mit dem Fehler wird erreicht), auf `low-2runs` und `high-2runs`. „Nichts ändert sich“ zählt erst danach.
5. ○ Die 20 Varianten je Fehlerklasse erneut prüfen. Je Variante und Klasse festhalten: neues Gegenbeispiel (welche Regel, Spur) oder keins; Zustände, Laufzeit, Speicher.
6. ○ Zweiter Teil: eine Eigenschaft gegen falsche Sperren. Ausgangspunkt sind die nachgestellten Fälle — der unbeteiligte Commit bei inkompatibler Aufzeichnung (vor dem 4.12. gesperrt, jetzt frei) und sein Gegenstück bei beschädigter Aufzeichnung (bleibt gesperrt). Zu klären, bevor etwas gebaut wird: Das Modell hat einen Bereich; ein „unbeteiligter Commit“ braucht eine Aktion, die nichts im Bereich ändert. Form der Eigenschaft (Invariante über `ENABLED`, oder Erreichbarkeitsprüfung je Zustand) am Werkzeug nachlesen, nicht aus dem Gedächtnis. Gegenprobe: Mit dem Wächter von vor dem 4.12. muss die Eigenschaft brechen.
7. ○ Ergebnistabelle und Notiz, Rohdaten ins Beleg-Repo, Offenes in `TODO.md`, unabhängiges Lesen, diesen Plan entfernen.

## Die 20 Bedingungen

Aus `results-low1.tsv`, `results-high1.tsv`, `results-low2conf.tsv` und `results-low2expl.tsv`: die Varianten, die in keiner Konfiguration eine Regel brechen. Die Nummer ist die Position in `mutate2.py` (`MUTANTS`); die Zeile ist die Stelle in `docs/model/AreaLifecycle.tla` auf `main` (`2c21a12c`). Die Zuordnung zum Grund ist meine Lesart der Tabelle in der Notiz vom 28.11., die die Bedingungen in Worten nennt, nicht mit Nummer.

| Nr. | Entfernte Bedingung                                                                 | Zeile | Grund laut Notiz vom 28.11.                | Mit zwei Läufen geprüft |
|----:|-------------------------------------------------------------------------------------|------:|--------------------------------------------|-------------------------|
|   0 | Start: ein unentschiedener Preflight-Befund verweigert                              |   141 | folgt aus einer anderen Bedingung          | nein                    |
|   1 | Start, niedrig: Registrierung geschrieben                                           |   142 | folgt aus einer anderen Bedingung          | niedrig                 |
|   2 | Start, niedrig: erster Messlauf auf der committeten Registrierung                   |   142 | ein zweites Gate fragt dasselbe            | niedrig, beide Typen    |
|   5 | Start, niedrig: ein Probelauf wird verweigert                                       |   340 | folgt aus einer anderen Bedingung          | niedrig                 |
|   6 | Abschluss, Station 1: der Lauf ist abgeschlossen                                    |   152 | folgt aus einer anderen Bedingung          | niedrig                 |
|  11 | Kette, Station 2: jetzt eingefroren (hoch), erste Registrierung committet (niedrig) |   161 | zweites Gate (niedrig); folgt aus (hoch)   | niedrig, beide Typen    |
|  14 | Kette, Station 5: das Audit sah diesen Code                                         |   167 | das Modell erreicht den Fall nicht         | niedrig                 |
|  23 | Einfrieren: Registrierung geschrieben                                               |   269 | folgt aus einer anderen Bedingung          | nein                    |
|  24 | Einfrieren: der Preflight-Datensatz sah diesen Code und diese Registrierung         |   269 | ein zweites Gate fragt dasselbe            | nein                    |
|  25 | Analyse-Audit: frühere unentschiedene Befunde zuerst                                |   365 | das Modell erreicht den Fall nicht         | niedrig                 |
|  26 | Übernahme: Kette am Vorschlag, nur der Abschluss bleibt                             |   401 | die Kette bei der Übernahme                | niedrig                 |
|  27 | Übernahme: Kette am Vorschlag, nichts bleibt                                        |   401 | die Kette bei der Übernahme                | nein                    |
|  28 | Rücknahme: entfernt den Ergebnisblock des Reports                                   |   430 | das Modell erreicht den Fall nicht         | niedrig                 |
|  29 | Fortschrittsbericht: nur ohne Übernahme                                             |   420 | das Modell erreicht den Fall nicht         | niedrig                 |
|  30 | Übergabe: nur ohne Übernahme                                                        |   438 | das Modell erreicht den Fall nicht         | nein                    |
|  31 | Entscheidungs-Review: eine neue Entscheidung verlangt ein neues                     |   378 | das Modell erreicht den Fall nicht         | niedrig                 |
|  34 | Report-Review gebunden an: den Block des Reports                                    |   211 | der Fingerabdruck liest mehr als die Regel | niedrig                 |
|  35 | Report-Review gebunden an: die Registrierung                                        |   211 | der Fingerabdruck liest mehr als die Regel | niedrig, beide Typen    |
|  37 | Report-Review gebunden an: Einfrieren und Preflight-Datensatz                       |   212 | der Fingerabdruck liest mehr als die Regel | nein                    |
|  38 | Report-Review gebunden an: jeden Lauf des Bereichs                                  |   213 | der Fingerabdruck liest mehr als die Regel | niedrig                 |

„Niedrig“ in der letzten Spalte heißt: am 28.11. auf niedrigen Wiederholkosten, konfirmatorisch, mit zwei Läufen gehalten. Bei hohen Wiederholkosten lief am 28.11. keine Variante mit zwei Läufen; sechs liefen nur mit einem Lauf.

## Abbruchgrenzen (festgelegt am 29.11., gelten)

- Zustandsraum über dem Zehnfachen des Ausgangswerts einer Konfiguration: abbrechen und als Grenze der Mittel melden, nicht als Befund.
- Nur die kleinen Konfigurationen mit zwei Läufen (`low-2runs`, `high-2runs`; nicht `low-1run`, dort bleiben die Einfrier-Prüfungen unerreichbar). Die große `high`-Konfiguration füllte ohne Fehleraktion 24 GB Platte.
- Keine Vorhersage, wie viele Bedingungen sich als nötig erweisen.
- TLC-Läufe über zwei Minuten im Hintergrund, mit vollständigem Log und Exit-Status je Lauf; ein Lauf zur Zeit.

## Entscheidungen

- Kein Eingriff in labkits Gates, keine entfernte Prüfung, auch nicht bei „redundant“ (Autor, 2026-12-04). Das Ergebnis ist die Grundlage für die offene Entscheidung zur Vereinfachung der Gates (`TODO.md`, „Offene Entscheidungen“, Punkt 11 b).
- „Redundant“ heißt immer „im geprüften Modell“: Was das Modell nicht kennt (Commit am Hook vorbei, Stop-Hook, stimmige Fälschung über mehrere Dateien, mehrere Bereiche), bleibt als Grenze in der Tabelle stehen.

## Geprüft und nicht geprüft

- Geprüft (Schritt 1): Die Ersetzungsziele aller 20 Varianten aus `mutate2.py` kommen im Modell auf `main` je genau einmal vor (Skript im Scratchpad der Sitzung vom 4.12., Ausgabe: 38 von 40 Zielen einmal, 2 keinmal). Die zwei fehlenden sind keine der 20: Es sind die beiden Varianten zur Bereichsauswahl, deren Text die Verkleinerung vom 28.11. ersetzt hat.
- Nicht geprüft: ob TLC eine Eigenschaft über `ENABLED` in der gebrauchten Form trägt; ob `mutate2.py` als Ganzes läuft (es liest das Modell aus einem Worktree, den es nicht mehr gibt, und bricht an den zwei fehlenden Zielen ab) — für den Piloten entsteht ein eigenes Skript, das nur die 20 nimmt.
- Beim Lesen aufgefallen, für Schritt 3: Die Verfahrensschritte der Notiz vom 4.12. (ein unbeteiligter Commit, die Bereichsauswahl über die Eingaben des übernommenen Laufs) hängen im Modell an `AreaTouched`; dort entscheidet sich, ob eine nicht lesbare Aufzeichnung den Bereich erreicht.
