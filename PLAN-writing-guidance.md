# Plan: Schreibstil für Forschungsprotokolle und Dokumentation in Labkit verankern

**Stand:** 2026-11-29 · Schritt 3 von 4 · arbeitet

**Ziel.** Labkits Agentenanweisungen verlangen einen wissenschaftlichen Schreibdurchgang für Forschungsinhalte und einen technischen Schreibdurchgang für Anleitungen. Die Anleitung funktioniert ohne persönliche Skills und gilt über den gemeinsamen Einstieg für Codex und Claude.

**Fertig, wenn:** Die ausgelieferte Anleitung die Textsorten und Prüfpunkte erklärt, die Projektvorlage darauf verweist, ein neu erzeugtes Projekt den Verweis enthält, ein unabhängiger Leser den Diff geprüft hat und die ganze Suite Exit 0 hat.

## Schritte

1. ✓ Bestehende Anweisungen, Vorlagen und ihre Leser geprüft; eigener Worktree mit eigener Umgebung eingerichtet, editierbar gegen dessen Code installiert.
2. ✓ Wissenschaftlichen und technischen Schreibdurchgang im ausgelieferten Leitfaden beschrieben, im Repo-Einstieg und in der Projektvorlage verankert; Changelog ergänzt.
3. → Erzeugung eines Projekts, Verweise, unabhängigen Leser und vollständige Prüfungen durchführen.
4. ○ Eigene Änderungen committen, Plan entfernen und im Hauptcheckout übernehmen, wenn dessen Stand das erlaubt.

## Entscheidungen

- Max hat am 2026-11-29 die Aufnahme in Labkits Anweisungen beauftragt. Keine neue automatische Modellprüfung und keine zusätzliche Laufsperre.
- Vorhandene persönliche Skills werden verwendet, wenn verfügbar; die ausgelieferte Anleitung enthält die nötigen Kriterien selbst.
- Eigener Worktree `/private/tmp/labkit-writing-guidance`, Branch `codex/protocol-writing-guidance`, Ausgangsstand `f1302f27`. Der fremde Auftrag `PLAN-model-abgleich.md` bleibt unverändert.

## Geprüft und nicht geprüft

- Geprüft: `tests/test_agent_surface.py`, `tests/test_template_ties.py`, `tests/test_scaffold.py`: 105 Tests und 97 Untertests, Exit 0. `just guard`: 131 Tests und 116 Untertests, Exit 0. Unabhängiger Leser `writing_instructions_review`: Diff der vier geänderten Dateien samt Kontext, keine Verständlichkeitsbefunde. `labkit-next --guide` gibt den neuen Abschnitt aus, Exit 0.
- Nicht geprüft: Erzeugung gegen den noch zu erstellenden Commit und vollständige Suite. Erzeugung mit dem alten Release-Pin wurde wie vorgesehen verweigert, Exit 2; kein Release und kein Push beauftragt. `plan-view` versucht, aber WezTerm-Socket nicht erreichbar.
