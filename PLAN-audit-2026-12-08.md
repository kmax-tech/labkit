# Plan: die acht offenen Punkte des Audits vom 2026-12-08 beheben, dann erst `v0.120.0`

**Stand:** 2026-12-08 · Schritt 9 von 11 · wartet auf den Autor: neue Sitzung für Punkt 8

**Ziel.** Die Befunde des Audits ([Note](docs/notes/2026-12-08-audit-before-0.120.0.md), Liste in `TODO.md`, Abschnitt „Audit 2026-12-08“) sind behoben: die Anleitung für Agenten sagt, was der Code tut; vier kleine Fehler mit Wirkung sind zu; doppelte Logik hat wieder eine Heimat. Das Release wartet darauf.

**Fertig, wenn:** jeder geänderte oder neue Test einmal rot war, ein unabhängiger Leser den Diff gelesen hat, `.githooks/checks full` auf dem Endstand Exit 0 gibt und je Punkt ein Commit liegt.

## Schritte

Erster Durchgang, Punkte 1 bis 7:

1. ✓ Anleitung: Kriterium und Datenzahlen; der Beispiel-Durchlauf lässt die Fallzahl vom Lauf berechnen.
2. ✓ Kopie der ungetrackten Quellen bei Skriptnamen mit Umlaut; ein verweigertes Auflisten ist ein Fehler.
3. ✓ `codex-hook` Exit 1 für jeden fehlgeschlagenen Lesezugriff.
4. ✓ Estimator-Gerüst verweigert eine fehlende Items-Datei.
5. ✓ Abgeschnittene letzte Zeile unteilbar zurückgeschrieben.
6. ✓ `report-check --if-reported` nennt den nicht verglichenen Lauf; eine Meldungsfunktion.
7. ✓ Formulierungen.
8. ✓ Unabhängiger Leser hat gelesen (sechs Befunde, vier eingearbeitet, zwei in TODO); ganze Suite Exit 0 (5011 bestanden, 1 übersprungen); Commits `7693c97a` bis `f1e34eb8`, Changelog danach.

Zweiter Durchgang, Punkt 8 (neue Sitzung, Stand in `TODO.md`, Abschnitt „Audit 2026-12-08“):

9. ○ Sechs Paare doppelter Logik je auf eine Heimat; Regeln für `tests/test_one_home.py`.
10. ○ Unabhängiger Leser, ganze Suite, Commits.
11. ○ Release-Kommando an den Autor.

## Entscheidungen

- Autor, 2026-12-08: alle acht Punkte vor dem Release.
- Autor, 2026-12-08, zu Punkt 1: nur Text. Die Pflicht zu `--data-counts` nach einem Vorbereitungslauf gilt nur für die Arten, die diesen Weg haben. Bei einer Berechnung nennt „Data / scope“ Quelle, Auswahl und Skript; berichtete Fallzahlen stammen aus der tatsächlichen Verarbeitung; eine getippte Zahl ist kein geprüfter Nachweis. „(12 cases)“ im Beispiel nur entfernen, wenn die Zahl an der Ergebnisstelle nachvollziehbar bleibt. Keine Erweiterung von `--data-counts`.
- Autor, 2026-12-08, zu Punkt 6: `report-check` nennt den betroffenen Lauf und die ausgelassene Prüfung, kein „ungeprüft“ pauschal, kein zusätzlicher Blocker, dieselbe Meldungsfunktion wie beim Commit; der Stop bleibt still.

## Geprüft und nicht geprüft

- Geprüft: je Punkt 2 bis 6 ein neuer Test, einmal rot gesehen; `just guard`, ruff und pyright Exit 0 auf dem Stand vor der Suite; der Durchlauf-Test (`tests/test_workflow_example.py`) grün mit der vom Lauf berechneten Fallzahl.
- Nicht geprüft: ein Lauf mit Modell, Linux.
