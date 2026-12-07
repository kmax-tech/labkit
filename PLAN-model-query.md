# Plan: Die Vorabfrage am Zustandsmodell als Methode erproben

**Stand:** 2026-12-07 · Schritt 2 von 6 · arbeitet

**Ziel.** Wissen, ob ein einziger Lauf auf dem unveränderten Modell richtig sagt, welche der zwanzig Varianten (je eine Bedingung entfernt) einen eigenen Lauf brauchen, und ob das Aufwand spart. Auftrag: `TODO.md`, „Vorschläge, die weitere Belege brauchen", Punkt 7 (b); Ausgangslage: [Note zum Fehler-Piloten](docs/notes/2026-12-07-model-fault-pilot.md). An labkits Gates und an `docs/model/` ändert sich nichts.

**Fertig, wenn:** die Abfrage an den Prüffällen unten bestanden oder versagt hat, ihr Aufwand neben dem der Variantenläufe steht und eine Note beides festhält.

## Die Abfrage

Eine Abfrage-Datei lädt das unveränderte Modell und jede Variante nebeneinander (`INSTANCE`) und prüft in jedem erreichten Zustand des unveränderten Modells: Erlaubt die Variante hier einen Schritt, den das Modell nicht erlaubt, oder umgekehrt? Meldet sie für eine Variante keinen solchen Zustand, erreichen beide dieselben Zustände über dieselben Schritte, und die Variante braucht keinen eigenen Lauf. Meldet sie einen, heißt das nur: eigener Lauf nötig — nicht, dass die Bedingung etwas schützt. Die Abfrage entsteht mechanisch aus den Ersetzungen des Piloten (`variants.py`), nicht von Hand je Bedingung.

## Vorab festgelegt

- Nur `low-2runs`, ohne Fehler und unter jedem der acht Fehler, die dort vorkommen. `high` nicht: erst wenn die Methode trägt.
- Prüffälle, an denen die Methode versagt: (1) Die zwei Varianten, die im Piloten eine Regel brechen (Start: Registrierung geschrieben, unter „Registrierungsfeld geleert"; `finalize`: Lauf abgeschlossen, unter „Ergebnis von Hand"), werden nicht als verschieden gemeldet. (2) Das unveränderte Modell, als Variante geladen, wird als verschieden gemeldet. (3) Eine Variante gilt als gleich, aber ihr Lauf im Piloten hat unter derselben Konfiguration andere Zustandszahlen als das unveränderte Modell.
- Keine Vorhersage, wie viele Varianten als gleich gemeldet werden.
- Abbruch als Grenze der Mittel, kein Befund: ein Abfragelauf über 30 Minuten oder ein Protokoll über 2 GB.
- Aufwand: Laufzeit der Abfrageläufe gegen die Laufzeit der Variantenläufe des Piloten, die sie ersetzt hätten; eine Hochrechnung auf `high` nur als Schätzung, als solche benannt.

## Schritte

1. ✓ Vorversuch mit zwei Varianten: TLC wertet die Form aus; ohne Fehler kein Unterschied für „Registrierung geschrieben", unter „Registrierungsfeld geleert" 8388 Zustände (Scratchpad, 41 s und 148 s).
2. → Abfrage für alle zwanzig Varianten erzeugen, je Konfiguration ein Lauf.
3. ○ Prüffälle (1) bis (3) auswerten.
4. ○ Aufwand gegenüberstellen.
5. ○ Unabhängiger Leser für Skript und Auswertung.
6. ○ Note in `docs/notes/`, Rohdaten ins interne Beleg-Repo, TODO nachziehen, diesen Plan entfernen.

## Entscheidungen

- Erprobung beauftragt vom Autor am 2026-12-07, mit der Korrektur: „im Modell entbehrlich" ist kein Fall von „sperrt nie allein".
- Die Abfrage vergleicht ganze Schritte statt einer von Hand geschriebenen Bedingung je Variante (Entscheidung der Sitzung): Sie entsteht mechanisch und erfasst auch Varianten, die ändern, was ein Schritt schreibt.

## Geprüft und nicht geprüft

- Geprüft: nur der Vorversuch in Schritt 1.
- Nicht geprüft: alles Weitere.
