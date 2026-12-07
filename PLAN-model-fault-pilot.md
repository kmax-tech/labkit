# Plan: Modellpilot — Fehlerklassen im Zustandsmodell, die 20 Varianten erneut, eine Eigenschaft gegen falsche Sperren

**Stand:** 2026-12-07 · Schritt 7 von 7 · fertig (alle zehn gezielten Läufe auf `high-2runs` beendet, zwei davon an der Plattengrenze ohne Aussage; Ergebnis in der Notiz `docs/notes/2026-12-07-model-fault-pilot.md` auf dem Branch `model-faults`, Offenes in `TODO.md`)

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
2. ✓ Ausgangswerte messen: `low-2runs` und `high-2runs` unverändert (Zustände, Laufzeit, Speicher, Platte). Das ist der Nenner für die Abbruchgrenze. Dazu jede der 20 Varianten einmal ohne Fehleraktion auf beiden Konfigurationen (siehe „Die 20 Bedingungen“, letzte Spalte): Ohne diesen Lauf lässt sich ein späteres Gegenbeispiel nicht der Fehleraktion zuschreiben.
3. ✓ Fehleraktion ins Modell, je Klasse einzeln schaltbar über eine Konstante: ein Artefakt geändert; ein Artefakt gelöscht; die Aufzeichnung eines Laufs in drei Zuständen — lesbar, fehlend oder beschädigt (auch ohne Schemaversion), inkompatibel (andere Schemaversion). Nicht gefälscht werden die historischen Bezugswerte (`rec`, `first`) und die Prüfmechanik. Dazu das Hilfsbit „bleibende Verletzung“ und die Eigenschaft `[](Hold => ~unresolvedViolation)`; ein Fehler, den ein späterer erlaubter Schritt ganz repariert, zählt nicht. Ergebnis: Commits `aeec4bac`, `b2358d7a`, `dc026bbe` im Worktree; siehe „Fehleraktion (Schritt 3 und 4)“.
4. ✓ Je Fehlerklasse zuerst die Erreichbarkeit zeigen (ein Zustand mit dem Fehler wird erreicht), auf `low-2runs` und `high-2runs`. „Nichts ändert sich“ zählt erst danach. Ergebnis: siehe „Fehleraktion (Schritt 3 und 4)“.
5. → Die 20 Varianten je Fehlerklasse erneut prüfen. Je Variante und Klasse festhalten: neues Gegenbeispiel (welche Regel, Spur) oder keins; Zustände, Laufzeit, Speicher.
6. ✓ Zweiter Teil: eine Eigenschaft gegen falsche Sperren. Ausgangspunkt sind die nachgestellten Fälle — der unbeteiligte Commit bei inkompatibler Aufzeichnung (vor dem 4.12. gesperrt, jetzt frei) und sein Gegenstück bei beschädigter Aufzeichnung (bleibt gesperrt). Zu klären, bevor etwas gebaut wird: Das Modell hat einen Bereich; ein „unbeteiligter Commit“ braucht eine Aktion, die nichts im Bereich ändert. Form der Eigenschaft (Invariante über `ENABLED`, oder Erreichbarkeitsprüfung je Zustand) am Werkzeug nachlesen, nicht aus dem Gedächtnis. Gegenprobe: Mit dem Wächter von vor dem 4.12. muss die Eigenschaft brechen. Ergebnis: siehe „Falsche Sperren (Schritt 6)“.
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

## Ausgangswerte (Schritt 2)

TLC 1.7.4, 11 Kerne, Aufruf wie `docs/model/build.sh`; Rohdaten und Skripte: `/Users/max/projects/labkit-evidence/2026-12-04-model-fault-pilot/` (`baseline.tsv`, `variants-nofault.tsv`, `logs/`).

| Konfiguration |   Zustände | Laufzeit | Speicher (Spitze) | Abbruchgrenze (Zehnfaches) |
|---------------|-----------:|---------:|------------------:|---------------------------:|
| `low-2runs`   |    296 586 |      8 s |            1,0 GB |                  2 965 860 |
| `high-2runs`  | 64 985 932 |    555 s |            4,5 GB |                649 859 320 |

Platte: bei `low-2runs` nicht messbar (der Lauf ist kürzer als der Messabstand von fünf Sekunden); bei `high-2runs` nach 71 Sekunden und 12 Millionen Zuständen 1,2 GB, der Wert für den ganzen Lauf kommt mit den Variantenläufen.

Die 20 Varianten ohne Fehleraktion auf `low-2runs`: alle halten alle 14 Regeln (je 8 bis 22 s). Zwei Varianten vergrößern den Zustandsraum schon ohne Fehleraktion: der Probelauf bei niedrigen Kosten auf das 5,5-Fache, die Übernahme ohne Kette auf das 7,6-Fache. Die Abbruchgrenze zählt deshalb je Lauf gegen den Ausgangswert der unveränderten Konfiguration, wie festgelegt; für diese zwei Varianten bleibt wenig Raum.

Die 20 Varianten ohne Fehleraktion auf `high-2runs`: 19 halten alle 14 Regeln, zwölf davon mit genau dem Zustandsraum des Ausgangswerts, sieben mit dem 1,003- bis 1,25-Fachen (größte: Nr. 26 mit 80,9 Millionen); Laufzeit je Lauf 493 bis 1 256 s, Speicher 4,5 GB, Platte 2,5 bis 3,0 GB. Eine Ausnahme bei der Platte: Nr. 38 belegte 9,9 GB bei unverändertem Zustandsraum; woran das lag, habe ich nicht untersucht. Die Übernahme ohne Kette (Nr. 27) habe ich von Hand abgebrochen: 475 Millionen Zustände (7,3-fach, unter der Grenze), aber 30 GB Platte bei 17 GB Rest. Das ist eine Grenze der Mittel, kein Befund; sie gilt für diese Variante auf `high-2runs` in jedem weiteren Schritt. Das Messskript bricht seither unter 20 GB freier Platte selbst ab. Der Rechner schlief von 21:08 bis 23:49 Uhr; die Laufzeiten sind deshalb nur als Größenordnung zu lesen. Rohdaten: `variants-nofault.tsv`, `stopped-by-hand.tsv` im Evidence-Ordner.

## Am Code gelesen, für Schritt 3

1. **labkit hält geänderte und gelöschte Aufzeichnungen schon heute, das Modell kennt diese Prüfung nicht.** `labkit/formats/evidence.py` vergleicht Audit-Datensätze und die Dateien abgeschlossener Läufe mit dem letzten Commit; eine Änderung oder Löschung hält den Commit, der Ausweg ist das Wiederherstellen aus git. Das README des Modells führt sie unter „Not modelled“ (Station 0 der Kette). Eine Fehleraktion ohne diese Prüfung würde Fälle als durchgelassen melden, die labkit hält. Schritt 3 nimmt die Prüfung deshalb als Wächter ins Modell auf (nur im Modell). Ihre Grenze laut Docstring: Eine Aufzeichnung, die kein Commit je hielt, hat keinen Zeugen.
2. **Der Code unterscheidet vier Zustände einer Laufaufzeichnung, nicht drei.** Lesbar; ohne `config.json` (`runs.read_data` gibt `None`, die Bereichsauswahl nimmt dann keine Eingaben an, die Kette nennt den fehlenden Lauf); beschädigt oder ohne ganzzahlige Version (`RunConfigError`, der Bereich gilt als erreicht); andere ganzzahlige Version (nicht erreicht, wird genannt). Der Auftrag fasst „fehlend oder beschädigt“ zusammen. Das Modell führt die beiden als getrennte Werte innerhalb derselben Fehlerklasse, weil die Bereichsauswahl sie verschieden behandelt (`labkit/formats/scope_sha.py:527`).
3. **Eine inkompatible Aufzeichnung entsteht ohne Dateiänderung:** Die gepinnte labkit-Version wechselt, die Aufzeichnungen bleiben. Die Fehleraktion dieser Klasse lässt deshalb die Merker des letzten Commits unberührt; die Klassen „fehlend“ und „beschädigt“ ändern eine Datei im Bereich.

## Fehleraktion (Schritt 3 und 4)

Zehn Fehlerarten, höchstens eine je Pfad, über die Konstante `Faults` je Konfiguration geschaltet; alle Konfigurationen im Repo setzen `Faults = {}`. Ohne Fehler ergibt das Modell genau die Ausgangswerte (296 586 und 64 985 932 Zustände, alle 14 Regeln halten; `faults-none.tsv`, auf `high-2runs` zuletzt vor den Korrekturen an der Buchhaltung gemessen, die ohne Fehler abgeschaltet ist).

Was das Modell dafür aus dem Code neu bekam, außer den Fehleraktionen selbst:

- den Zustand der Laufaufzeichnung (lesbar, fehlend, beschädigt, andere Schema-Version), den Abschluss, Audit, Übernahme und Bereichsauswahl lesen;
- die Prüfung des Commits auf geänderte oder gelöschte Laufaufzeichnungen (`labkit/formats/evidence.py`) und auf gelöschte Audit- und Preflight-Aufzeichnungen, auch wenn noch kein Commit sie enthielt (`labkit/formats/attempts.py`, `unstaged_losses`: `labkit-audit` führt ein Journal);
- die Prüfung des Commits auf einen Ergebnisblock ohne übernommenen Lauf (`labkit/checks/report_blocks.py`, `block_gaps`).
- Für die Fehlerart „Aufzeichnung einer anderen Schema-Version“ stehen die Regeln nur auf Commits, die den Bereich berühren (`Stated <- AreaStated`): Nach der Entscheidung vom 4.12. geht ein Commit außerhalb des Bereichs durch, und er hält nichts vom Bereich neu fest.

Alle vier Lücken zeigten sich als Gegenbeispiel am unveränderten Modell; in jedem Fall hält labkit den Zustand, das Modell kannte die Prüfung nicht. Keines der Gegenbeispiele ist ein Befund an labkit.

Eigenschaft: Der Commit lässt keine übernommene Zahl durch, an deren Geschichte ein Fehler hängt, den kein Kommando neu geschrieben hat (`HeldWithoutViolation`; `AreaCommitWithoutViolation` für Commits, die den Bereich berühren). Was als repariert gilt, führt das Modell in einer eigenen Buchhaltung, die keine Prüfung liest. Ein von Hand geschriebener Freeze, eine von Hand eingetragene Übernahme oder ein von Hand getippter Ergebnisblock zählt nicht als stehender Fehler, sobald der Zustand dem gleicht, den das Kommando schreibt: labkit kann beide nicht unterscheiden, und alle Prüfungen auf dem Zustand sind gelaufen. Ein Lauf, der vorher gestartet ist, behält seine Markierung. Die erste Fassung zählte jede Handschrift und brach an vier harmlosen Pfaden.

Jede Fehlerart allein, unverändertes Modell, Modellfassung `dc026bbe` (`faults-base.tsv`, `faults-base-high.tsv`):

| Fehlerart                               | `low-2runs`: tritt ein | Zahl mit stehendem Fehler erreichbar | Regeln und Eigenschaften |  Zustände | × Ausgangswert | `high-2runs`: tritt ein | Zahl mit stehendem Fehler erreichbar | Regeln und Eigenschaften                                      |
|-----------------------------------------|------------------------|--------------------------------------|--------------------------|----------:|---------------:|-------------------------|--------------------------------------|---------------------------------------------------------------|
| Freeze von Hand im Kopf                 | nein                   | nein                                 | halten (leer)            |   296 586 |            1,0 | ja                      | nein                                 | halten (180 755 982 Zustände, 2,8-fach, 51 min, 21 GB Platte) |
| Ergebnis von Hand im Kopf               | ja                     | ja                                   | halten                   | 1 922 504 |            6,5 | ja                      | ja                                   | nicht gelaufen                                                |
| Ergebnisblock von Hand im Bericht       | ja                     | nein                                 | halten                   |   748 418 |            2,5 | ja                      | nicht gelaufen                       | nicht gelaufen                                                |
| Registrierungsfeld geleert              | ja                     | ja                                   | halten                   |   930 674 |            3,1 | ja                      | ja                                   | nicht gelaufen                                                |
| Preflight-Aufzeichnung gelöscht         | nein                   | nein                                 | halten (leer)            |   296 586 |            1,0 | ja                      | ja                                   | halten (182 559 626 Zustände, 2,8-fach, 50 min, 19 GB Platte) |
| Audit-Aufzeichnung gelöscht             | ja                     | ja                                   | halten                   |   562 930 |            1,9 | ja                      | ja                                   | nicht gelaufen                                                |
| Bericht gelöscht                        | ja                     | ja                                   | halten                   |   683 048 |            2,3 | ja                      | ja                                   | nicht gelaufen                                                |
| Laufaufzeichnung fehlt                  | ja                     | ja                                   | halten                   | 1 657 264 |            5,6 | ja                      | ja                                   | nicht gelaufen                                                |
| Laufaufzeichnung beschädigt             | ja                     | ja                                   | halten                   | 1 657 264 |            5,6 | ja                      | ja                                   | nicht gelaufen                                                |
| Laufaufzeichnung anderer Schema-Version | ja                     | ja                                   | halten                   |   791 620 |            2,7 | ja                      | ja                                   | nicht gelaufen                                                |

„Zahl mit stehendem Fehler erreichbar“ heißt: Das Modell erreicht einen Zustand mit übernommenem Lauf und unrepariertem Fehler; dass die Eigenschaften halten, heißt, der Commit lässt ihn nicht durch. Wo der Zustand nicht erreichbar ist, halten die Eigenschaften leer. Der Freeze von Hand erreicht ihn auch auf `high-2runs` nicht: Ein Start unter einem Freeze, den keine entschiedene Aufzeichnung dieses Stands trägt, wird abgelehnt.

Grenzen der Fehleraktion: ein Fehler je Pfad; ein Fehler ändert nicht, was ein Lauf beim Start festhielt; eine einmal gehaltene gelöschte Aufzeichnung bleibt gehalten (das Modell hat kein Wiederherstellen); stimmige Fälschungen über mehrere Dateien kommen nicht vor; eine von Hand angelegte Audit-Aufzeichnung (nicht im Journal) kommt nicht vor; die Buchhaltung über das, was `labkit-adopt` geschrieben hätte, liest die Kette des Modells und ist in einer Variante, die die Kette schwächt, ebenso schwächer.

## Die 20 Bedingungen unter Fehlern (Schritt 5)

`low-2runs`, Modellfassung `dc026bbe`, jede Variante ohne Fehler und unter den acht Fehlerarten, die dort eintreten (`variants-faults.tsv`, 180 Läufe; Tabelle aus `per_condition.py`): 164 halten, 2 brechen eine Regel, 14 über der Zehnfach-Grenze abgebrochen. Ohne Fehler halten alle 20.

| Nr. | Bedingung                                              | Ergebnis auf `low-2runs`                                                                                                                            |
|-----|--------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------|
| 1   | Start: Registrierung geschrieben                       | **Schutzzweck:** Nach dem Commit der Registrierung wird ein Feld geleert, die Messung startet trotzdem (`NoMeasurementWithoutRegistration`)         |
| 6   | Abschluss: Lauf abgeschlossen                          | **Schutzzweck:** Ein laufender Lauf wird von Hand als Ergebnis eingetragen, auditiert, übernommen und committet (`CommittedNumberFromCompletedRun`) |
| 0   | Start: unentschiedener Preflight-Befund                | greift nur auf `high-2runs`                                                                                                                         |
| 23  | Freeze: Registrierung geschrieben                      | greift nur auf `high-2runs`                                                                                                                         |
| 24  | Freeze: Aufzeichnung sah diesen Stand                  | greift nur auf `high-2runs`                                                                                                                         |
| 37  | Berichtsreview gebunden an Freeze und Preflight        | greift nur auf `high-2runs`                                                                                                                         |
| 2   | Start: erste Messung auf committeter Registrierung     | redundant unter 7 Fehlerarten; unter „Ergebnis von Hand“ abgebrochen                                                                                |
| 5   | Start: Probe abgelehnt                                 | redundant unter 3 Fehlerarten; unter 5 abgebrochen                                                                                                  |
| 27  | Übernahme: Kette am Vorschlag (nichts behalten)        | unter allen 8 Fehlerarten abgebrochen; keine Aussage                                                                                                |
| 11  | Kette 2: erste Registrierung committet                 | im geprüften Modell redundant                                                                                                                       |
| 14  | Kette 5: Audit auf diesem Code                         | im geprüften Modell redundant                                                                                                                       |
| 25  | Audit: frühere unentschiedene Befunde zuerst           | im geprüften Modell redundant                                                                                                                       |
| 26  | Übernahme: Kette am Vorschlag (nur Abschluss behalten) | im geprüften Modell redundant                                                                                                                       |
| 28  | Zurückziehen entfernt den Ergebnisblock                | im geprüften Modell redundant                                                                                                                       |
| 29  | Zwischenbericht nur ohne Übernahme                     | im geprüften Modell redundant                                                                                                                       |
| 30  | Übergabe nur ohne Übernahme                            | im geprüften Modell redundant                                                                                                                       |
| 31  | Entscheidungsreview: neue Entscheidung, neues Review   | im geprüften Modell redundant                                                                                                                       |
| 34  | Berichtsreview gebunden an den Block                   | im geprüften Modell redundant                                                                                                                       |
| 35  | Berichtsreview gebunden an die Registrierung           | im geprüften Modell redundant                                                                                                                       |
| 38  | Berichtsreview gebunden an jeden Lauf                  | im geprüften Modell redundant                                                                                                                       |

„Redundant“ heißt hier: auf `low-2runs`, ohne Fehler und unter jeder der acht Fehlerarten einzeln, brechen weder die 14 Regeln noch die zwei Eigenschaften.

`high-2runs`: Ein Lauf mit Fehlerart kostet dort rund 50 Minuten und 20 GB Platte beim 2,8-Fachen; die Fehlerarten mit dem 5,6- bis 6,5-Fachen laufen absehbar in den Plattenstopp. Gezielt laufen deshalb nur die Bedingungen 0, 11, 23, 24 und 37 unter „Freeze von Hand“ und „Preflight-Aufzeichnung gelöscht“ (zehn Läufe). Alle anderen Paare bleiben auf `high-2runs` ungeprüft.

Stand der zehn Läufe (`variants-faults-high.tsv`, Modellfassung `dc026bbe`):

| Nr. | Bedingung                                       | „Freeze von Hand“                                                                                 | „Preflight-Aufzeichnung gelöscht“ |
|-----|-------------------------------------------------|---------------------------------------------------------------------------------------------------|-----------------------------------|
| 0   | Start: unentschiedener Preflight-Befund         | **bricht** `CommittedNumberMeasuredFrozen` nach 108 784 Zuständen                                 | hält, 194 309 872 Zustände        |
| 11  | Kette 2: erste Registrierung committet          | hält, 180 755 982                                                                                 | hält, 182 559 626                 |
| 23  | Freeze: Registrierung geschrieben               | hält, 180 755 982                                                                                 | hält, 182 559 626                 |
| 24  | Freeze: Aufzeichnung sah diesen Stand           | abgebrochen bei 144 659 728 Zuständen: unter 20 GB freie Platte; Grenze der Mittel, keine Aussage | läuft                             |
| 37  | Berichtsreview gebunden an Freeze und Preflight | offen                                                                                             | offen                             |

Bei den Bedingungen 11 und 23 gleicht die Zustandszahl der des unveränderten Modells unter derselben Fehlerart (180 755 982 und 182 559 626). Das ist ein Hinweis, kein Nachweis, dass die Variante denselben Zustandsraum hat: Zwei verschiedene Räume können gleich viele Zustände haben. Belegt ist nur, dass die 14 Regeln und die zwei Eigenschaften in beiden halten.

Laufzeiten dieser Läufe taugen nur als Größenordnung: Der Rechner schlief in der Nacht zum 7.12. zeitweise trotz `caffeinate` (ein Lauf zeigt zwischen 01:38 und 08:02 Uhr kaum Fortschritt). Die Zustandszahlen sind davon nicht berührt.

## Falsche Sperren (Schritt 6)

Zwei Eigenschaften im Modell (Commit des Schritts im Worktree):

- `OutsideCommitPasses`: Nach dem Wechsel der Schema-Version geht ein Commit durch, der keine Datei des Bereichs ändert, solange der übernommene Lauf einer ist, den der Hook nicht lesen kann.
- `UnreadableRecordHeld`: Neben einem übernommenen Lauf, dessen Aufzeichnung beschädigt ist oder fehlt, hält der Hook jeden Commit.

Beide halten auf `low-2runs` (791 620 und 1 657 264 Zustände; `step6.tsv`). Gegenprobe: Mit der Bereichsauswahl von vor dem 4.12. bricht `OutsideCommitPasses` am nachgestellten Fall (übernehmen, committen, äußere Eingabe ändern, Schema wechselt). `ENABLED` war nicht nötig: Die Sperre ist der Wächter `Hold` selbst. Grenzen: Der einzige Commit außerhalb des Bereichs, den das Modell kennt, ist eine geänderte äußere Dateneingabe; `high-2runs` ist nicht gelaufen. Die erste Fassung der Eigenschaft war zu weit: Sie verlangte den Durchgang auch, wenn nach dem Wechsel ein neuer, lesbarer Lauf übernommen war, dessen geänderte Eingabe labkit zu Recht hält.

## Nebenbefunde am Code (nicht Teil des Modells, nicht selbst nachgeprüft)

Aus der Lektüre zur gelöschten Preflight-Aufzeichnung (Subagent, 5.12.): Eine von Hand angelegte Audit-Aufzeichnung steht nicht im Journal; fehlt sie später, bleibt beim Commit nur eine Warnung (`labkit/gates/protocol_report.py`, um Zeile 621 und 657). `finalize` prüft nicht, ob die im Kopf genannte Preflight-Aufzeichnung noch existiert. Beides geht nach Schritt 7 als offener Punkt in `TODO.md`.

## Abbruchgrenzen (festgelegt am 29.11., gelten)

- Zustandsraum über dem Zehnfachen des Ausgangswerts einer Konfiguration: abbrechen und als Grenze der Mittel melden, nicht als Befund.
- Nur die kleinen Konfigurationen mit zwei Läufen (`low-2runs`, `high-2runs`; nicht `low-1run`, dort bleiben die Einfrier-Prüfungen unerreichbar). Die große `high`-Konfiguration füllte ohne Fehleraktion 24 GB Platte.
- Keine Vorhersage, wie viele Bedingungen sich als nötig erweisen.
- TLC-Läufe über zwei Minuten im Hintergrund, mit vollständigem Log und Exit-Status je Lauf; ein Lauf zur Zeit.

## Entscheidungen

- Kein Eingriff in labkits Gates, keine entfernte Prüfung, auch nicht bei „redundant“ (Autor, 2026-12-04). Das Ergebnis ist die Grundlage für die offene Entscheidung zur Vereinfachung der Gates (`TODO.md`, „Offene Entscheidungen“, Punkt 11 b).
- „Redundant“ heißt immer „im geprüften Modell“: Was das Modell nicht kennt (Commit am Hook vorbei, Stop-Hook, stimmige Fälschung über mehrere Dateien, mehrere Bereiche), bleibt als Grenze in der Tabelle stehen.
- Die zehn gezielten Läufe auf `high-2runs` werden innerhalb der Abbruchgrenzen zu Ende geführt; berichtet wird jedes Ergebnis mit seinem tatsächlichen Prüfumfang (Autor, 2026-12-07).
- Die Vorabfrage (ein Lauf am unveränderten Modell fragt je Bedingung, ob sie in einem erreichbaren Zustand als einzige einen Schritt aufhält) geht als ungetesteter Methodenvorschlag in `TODO.md` und in die Notiz, nicht in diesen Piloten. Sie trägt nur für entfernte Übergangsbedingungen; eine Variante, die die Fortschreibung des Zustands oder die Bindung eines Reviews ändert, braucht weiter ihren eigenen Lauf. Gleiche Zustandszahlen allein sind kein Gleichheitsnachweis (Autor, 2026-12-07).

## Geprüft und nicht geprüft

- Geprüft (Schritt 1): Die Ersetzungsziele aller 20 Varianten aus `mutate2.py` kommen im Modell auf `main` je genau einmal vor (Skript im Scratchpad der Sitzung vom 4.12., Ausgabe: 38 von 40 Zielen einmal, 2 keinmal). Die zwei fehlenden sind keine der 20: Es sind die beiden Varianten zur Bereichsauswahl, deren Text die Verkleinerung vom 28.11. ersetzt hat.
- Nicht geprüft: ob TLC eine Eigenschaft über `ENABLED` in der gebrauchten Form trägt; ob `mutate2.py` als Ganzes läuft (es liest das Modell aus einem Worktree, den es nicht mehr gibt, und bricht an den zwei fehlenden Zielen ab) — für den Piloten entsteht ein eigenes Skript, das nur die 20 nimmt.
- Beim Lesen aufgefallen, für Schritt 3: Die Verfahrensschritte der Notiz vom 4.12. (ein unbeteiligter Commit, die Bereichsauswahl über die Eingaben des übernommenen Laufs) hängen im Modell an `AreaTouched`; dort entscheidet sich, ob eine nicht lesbare Aufzeichnung den Bereich erreicht.
