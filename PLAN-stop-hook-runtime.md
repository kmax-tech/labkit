# Plan: Der Stopp-Hook bleibt in einem großen Labor unter seiner Zeitgrenze und wird nach einem Ausreißer nicht immer langsamer

**Stand:** 2026-12-15 · Schritt 1 von 5 · arbeitet

**Ziel.** Heute braucht der Stopp-Hook im Paper-Labor 64 bis 70 s für eine Sitzung mit 3 511 geänderten Pfaden (Grenze 90 s), und ein Stopp über der Grenze behält seinen alten Vergleichsstand, so dass der nächste noch mehr prüft (`TODO.md`, „Prüfungsübersicht, Tests und Laufzeit“, Punkt 13). Danach findet labkit den Bereich eines Pfades einmal je Verzeichnis, ein abgebrochener Stopp setzt beim nächsten dort fort, wo er stand, und ein Test an einem großen künstlichen Repo zeigt Laufzeit und unveränderte Befunde vor jedem Release. Was geprüft wird, ändert sich nicht.

**Fertig, wenn:** der Großtest grün ist und dieselben Befunde liefert wie vor dem Umbau; ein Szenariotest zeigt, dass ein Stopp nach einem abgebrochenen nicht mehr Pfade prüft als nötig und keinen Commit ungeprüft lässt; die ganze Suite hat Exit 0; ein unabhängiger Leser (`code-clarity`) hat den Diff gelesen.

## Schritte

1. → Großtest: künstliches Repo mit vielen Dateien, vielen Lauf-Ordnern, einem Bereich mit übernommenem Ergebnis, ohne Antwort-Cache; misst die Stopp-Prüfung und hält ihre Befunde fest (`slow`). Vorher die heutige Zeit messen, damit die Grenze des Tests begründet ist.
2. ○ `find_area` je Verzeichnis merken, innerhalb eines Aufrufs; Gültigkeit: gleiche Suchgrenze, gleicher Protokollbestand (Einwand Codex, `labkit/formats/repo.py:1162`).
3. ○ Abgebrochener Stopp: statt den Vergleichsstand festzuhalten und beim nächsten Mal alles erneut zu prüfen, eine Arbeitsliste der noch ungeprüften Commits bzw. Pfade führen. Kein Zurücksetzen des Stands: das ließe Commits ungeprüft (Einwand Codex, `labkit/gates/agent_hooks.py:213`).
4. ○ Großtest erneut: Zeit vorher/nachher abwechselnd gemessen, Befunde gleich.
5. ○ Ganze Suite, `code-clarity` auf den Diff, `TODO.md` nachziehen, CHANGELOG-Eintrag.

## Entscheidungen

- Autor, 2026-12-15: die Laufzeit-Fixes jetzt bauen, obwohl der Bau-Auslöser aus `TODO.md` (ein Stopp über 90 s) noch nicht erreicht ist.
- Nicht in diesem Plan: doppelte Git-Aufrufe innerhalb eines Hooks wiederverwenden. Der Autor hat das am 7.12. zurückgestellt, bis über den direkten Aufruf des Git-Programms entschieden ist (`TODO.md`, „Reihenfolge“).
- Getrennt davon, noch kein Bau: Erkunden als Note ([Entwurf](docs/notes/2026-12-15-exploration-as-note.md)).

## Geprüft und nicht geprüft

- Geprüft: noch nichts.
- Nicht geprüft: ein echtes Labor nach dem Umbau; die Hooks vor einem Kommando und nach einer Änderung.
