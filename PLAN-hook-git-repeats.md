# Plan: Wie viel Zeit der Hooks steckt in Git-Antworten, die sich innerhalb eines Aufrufs nicht ändern?

**Stand:** 2026-12-07 · Schritt 1 von 5 · arbeitet

**Ziel.** Eine begründete Schätzung, wie viel Wartezeit am Stop und am Commit wegfiele, wenn labkit dieselbe Git-Antwort innerhalb eines Hook-Aufrufs nur einmal holte, und Klarheit über zwei Nebenbefunde. Ausgangslage: [Note zur Hook-Laufzeit](docs/notes/2026-12-07-hook-runtime.md); Auftrag des Autors vom 2026-12-07. An labkit wird nichts gebaut.

**Fertig, wenn:** die Schätzung mit ihrer Herleitung in der Note steht, ein durchlaufender Stop und Commit gemessen sind und beide Nebenbefunde auf main nachgestellt oder als behoben belegt sind.

## Vorab festgelegt

- Gemessen wird labkit main (`0.119.0`) an Kopien von argmining27, jede Zahl als Median aus drei Aufrufen, die Aufrufe einzeln und nacheinander.
- Ein wiederholter Git-Aufruf zählt als **einsparbar**, wenn drei Dinge gelten: Er liest nur; seine Antwort (Ausgabe und Exit-Status) ist in diesem Lauf gleich der des früheren gleichen Aufrufs; und zwischen beiden liegt kein Git-Schreibzugriff auf denselben Index. Alles andere zählt als nicht einsparbar.
- Die Schätzung ist die Summe der Prozesszeit der einsparbaren Aufrufe, je Hook, für einen gehaltenen und einen durchlaufenden Fall. Sie bleibt eine Schätzung: Sie nimmt an, dass das Nachschlagen nichts kostet, und sie gilt für einen Bereich.
- Keine Vorhersage, wie hoch der Anteil ausfällt.
- Nicht Teil des Auftrags: mehrere Bereiche gemeinsam, hohe Wiederholkosten, jeder Umbau.

## Schritte

1. → Nebenbefund Traceback: der Hook nach einer Änderung an einem Bereich mit Laufaufzeichnungen älterer Schemaversion, unter main.
2. ○ Nebenbefund README: feststellen, weshalb eine Zeile in der `README.md` den Stempel ändert, an dem das Analyse-Audit hängt.
3. ○ Einen durchlaufenden Stop und Commit herstellen (der Stand unmittelbar nach der Übernahme in Bereich 14) und messen.
4. ○ Wiederholungen nach der Regel oben auszählen, gehalten und durchlaufend, Stop und Commit.
5. ○ Note ergänzen, Rohdaten ins interne Beleg-Repo, TODO nachziehen, diesen Plan entfernen.

## Entscheidungen

- Beide Aufträge erteilt vom Autor am 2026-12-07.
- Offen, beim Autor, nach Schritt 2: ob die README zum Stempel gehören soll.

## Geprüft und nicht geprüft

- Geprüft: noch nichts.
