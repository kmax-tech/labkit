# Plan: Nachmessen, was das Wiederverwenden von Git-Antworten innerhalb eines Hook-Aufrufs spart und wann es sicher ist

**Stand:** 2026-12-07 · Schritt 2 von 6 · arbeitet

**Ziel.** Der Autor kann über den Bau entscheiden: Er kennt die Zeiten von Stop und Commit unter einem echten `git commit`, weiß, welche Git-Antworten ein Hook-Aufruf gefahrlos zweimal benutzen darf, und hat Aufwand und Ersparnis in Zahlen. Auftrag und Grenzen: `TODO.md`, Reihenfolge-Tabelle, Zeile „Hooks: Git-Antworten innerhalb eines Hook-Aufrufs wiederverwenden“. An labkits Code ändert dieser Auftrag nichts; keine Prüfung wird entfernt oder abgeschwächt.

**Fertig, wenn:** eine Note unter `docs/notes/` die Messung unter `git commit`, die Einteilung der wiederholten Git-Aufrufe und die gemessene Ersparnis eines Probeaufbaus nennt, die TODO-Zeile auf „Entscheidung nötig“ steht und die Rohdaten im internen Beleg-Repo liegen.

## Schritte

1. ✓ Messaufbau: zwei Klone von argmining27 (gehalten bei `c902101`, durchlaufend bei `1549793`), deren `.venv/bin/claude-hook` labkit main über den installierten Einstieg startet; `core.hooksPath` gesetzt, sodass `git commit` den Hook selbst aufruft.
2. → Aufzeichnungslauf je Fall (Stop, Commit aus der Shell, `git commit`, `git commit -- PFAD`; gehalten und durchlaufend): jeder Git-Aufruf mit Antwort, jeder Schreibzugriff des Hooks auf Dateien, Zustand von Index, Refs und Arbeitsbaum vor und nach jedem fremden Programm.
3. ○ Einteilen, wovon die Antwort jedes wiederholten Aufrufs abhängt (nur Objekte, Refs, Index, Dateien im Arbeitsbaum), und ob der Hook dazwischen etwas davon ändert.
4. ○ Ersparnis messen statt schätzen: Probeaufbau im Messskript (nicht in labkit), der Antworten nach der Regel wiederverwendet; abwechselnd mit dem unveränderten Hook, je fünfmal; Ausgabe und Exit-Status müssen gleich bleiben.
5. ○ Aufwand eines Baus beziffern: Stellen in `labkit/formats/repo.py`, nötige Tests, was die Regel des Bauens wäre.
6. ○ Note, TODO-Zeile, Rohdaten ins Beleg-Repo; unabhängiger Leser liest Note und Messskripte; dann diesen Plan entfernen.

## Entscheidungen

- Autor, 2026-12-07: begrenzter Auftrag — nachmessen, Sicherheit klären, berichten; über den Bau entscheidet er danach.
- Sitzung, 2026-12-07: `git commit -- PFAD` wird als eigener Fall gemessen, weil git dem Hook dort einen eigenen, vorläufigen Index gibt (`GIT_INDEX_FILE`) und die Hausregel genau diese Form vorschreibt.
- Offen, beim Autor: bauen oder nicht — nach dem Bericht.

## Geprüft und nicht geprüft

- Geprüft: noch nichts.
- Nicht geprüft: mehrere Bereiche in einem Zug, hohe Wiederholkosten, ein Merge-Commit (`pre-merge-commit`), ein Commit aus einem Worktree.
