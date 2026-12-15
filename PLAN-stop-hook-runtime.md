# Plan: Der Stopp-Hook bleibt in einem großen Labor unter seiner Zeitgrenze und wird nach einem Ausreißer nicht immer langsamer

**Stand:** 2026-12-15 · Schritt 3 von 5 · wartet auf den Autor: Entwurf für den abgebrochenen Stopp, und ob die Git-Wiederverwendung jetzt gebaut wird

**Ziel.** Heute braucht der Stopp-Hook im Paper-Labor 64 bis 70 s für eine Sitzung mit 3 511 geänderten Pfaden (Grenze 90 s), und ein Stopp über der Grenze behält seinen alten Vergleichsstand, so dass der nächste noch mehr prüft (`TODO.md`, „Prüfungsübersicht, Tests und Laufzeit“, Punkt 13). Danach findet labkit den Bereich eines Pfades einmal je Verzeichnis, ein abgebrochener Stopp setzt beim nächsten dort fort, wo er stand, und ein Test an einem großen künstlichen Repo zeigt Laufzeit und unveränderte Befunde vor jedem Release. Was geprüft wird, ändert sich nicht.

**Fertig, wenn:** der Großtest grün ist und dieselben Befunde liefert wie vor dem Umbau; ein Szenariotest zeigt, dass ein Stopp nach einem abgebrochenen nicht mehr Pfade prüft als nötig und keinen Commit ungeprüft lässt; die ganze Suite hat Exit 0; ein unabhängiger Leser (`code-clarity`) hat den Diff gelesen.

## Schritte

1. ✓ Großtest `tests/test_stop_hook_scale.py` (`slow`): 2 000 Notizen in 5 Verzeichnissen außerhalb jedes Bereichs, an den Hooks vorbei committet; zählt die Bereichsabfragen und hält mit einem Zwilling fest, dass der Stopp dasselbe aufhält. Rot vorher: 36 074 Abfragen. Commit `cd2c9217`.
2. ✓ Bereich je Verzeichnis einmal gesucht (`repo.areas_of`), innerhalb eines Aufrufs, damit Suchgrenze und Protokollbestand gleich bleiben: 128 statt 36 074 Abfragen, Stopp im Test 4,6 statt 9,0 s. Commit `cd2c9217`.
3. ○ Abgebrochener Stopp: statt den Vergleichsstand festzuhalten und beim nächsten Mal alles erneut zu prüfen, eine Arbeitsliste der noch ungeprüften Commits bzw. Pfade führen. Kein Zurücksetzen des Stands: das ließe Commits ungeprüft (Einwand Codex, `labkit/gates/agent_hooks.py:213`).
4. ○ Großtest erneut: Zeit vorher/nachher abwechselnd gemessen, Befunde gleich.
5. ○ Ganze Suite, `code-clarity` auf den Diff, `TODO.md` nachziehen, CHANGELOG-Eintrag.

## Entscheidungen

- Autor, 2026-12-15: die Laufzeit-Fixes jetzt bauen, obwohl der Bau-Auslöser aus `TODO.md` (ein Stopp über 90 s) noch nicht erreicht ist.
- Nicht in diesem Plan: doppelte Git-Aufrufe innerhalb eines Hooks wiederverwenden. Der Autor hat das am 7.12. zurückgestellt, bis über den direkten Aufruf des Git-Programms entschieden ist (`TODO.md`, „Reihenfolge“).
- Getrennt davon, noch kein Bau: Erkunden als Note ([Entwurf](docs/notes/2026-12-15-exploration-as-note.md)).

## Geprüft und nicht geprüft

- Geprüft: `tests/test_stop_hook_scale.py` rot vor, grün nach Schritt 2; die elf Testdateien, die Bereichssuche und Hooks lesen, 384 bestanden; `just guard` Exit 0; Commit-Hook (schnell) Exit 0.
- Nicht geprüft: ein echtes Labor nach dem Umbau; die Hooks vor einem Kommando und nach einer Änderung.
