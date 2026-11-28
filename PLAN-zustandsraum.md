# Plan: Der Zustandsraum des Modells wird kleiner, ohne dass es weniger findet

**Stand:** 2026-11-28 · Schritt 2 von 6 · Mess-Subagent läuft (Bericht: `/private/tmp/claude-501/-Users-max-projects-labkit/435d0822-6bb5-411c-939d-d00867cfe0ac/scratchpad/size-measure/report.md:1`)

**Ziel.** Der Bau des Zustandsmodells (`docs/model/build.sh`) braucht weniger Zeit und Platte. Heute läuft `high-2runs-protocol` mit über 230 Mio. Zuständen und belegt dabei mehr als 11 GB; alle fünf Änderungsarten zusammen bei hohen Wiederholkosten liefen gar nicht durch (24 GB Platte voll).

**Fertig, wenn:** jede der fünf Prüfkonfigurationen weniger Zustände hat als vor dem Auftrag (Zahlen in `docs/model/check/`), alle Regeln weiter halten, und jede der drei Mutanten aus `docs/model/README.md` (Wächter auf den neuesten Lauf zurückgeschwächt) sowie je eine Mutante pro Verkürzung von TLC noch gefunden wird; `build.sh` Exit 0 auf dem Endstand.

**Grenzen.** Nur `docs/model/` (Modell, Konfigurationen, README, Ansichten). Am Code von labkit nichts. Keine Regel des Modells fällt weg oder wird gelockert. Die großen `high`-Konfigurationen laufen nie parallel (Platte); Subagenten prüfen nur an kleinen Konfigurationen.

## Schritte

1. → Grundlage: dieser Branch zweigt von `model-align` ab, bevor dessen Modelländerung (`AnalysisAudit` mit `--run`) committet ist. Nach den Commits dort auf `model-align` rebasen; erst dann wird am Modell gearbeitet.
2. → Messen (ein Subagent, nur lesend, in einer Kopie im Scratchpad): an `low-1run`, `low-1run-1edit` und `high-1run` die erreichbaren Zustände auf je eine Variable projizieren (TLC `-dump` oder eine VIEW je Variable) und zählen, welche Variable den Raum vervielfacht; dazu den Anteil des Commit-Schnappschusses `cm`.
3. ○ Verkürzen (je Hebel ein Subagent in eigenem Worktree, nach dem Messergebnis ausgewählt; Kandidaten: `cm` auf das kürzen, was die Regeln am Commit lesen; Versionszähler auf „gleich / geändert“; Prüfung je Regel mit den Aktionen, die sie berühren). Jeder: Änderung, alle Regeln an den kleinen Konfigurationen, die drei Mutanten aus der README plus eine eigene, Zustandszahlen vorher/nachher.
4. ○ Auswahl und Zusammenführung durch die Hauptsitzung; unabhängiges Gegenlesen des Modell-Diffs.
5. ○ `build.sh` einmal allein auf dem Endstand; README („The full check and its limits“, Zahlen) nachziehen.
6. ○ Commits je Schritt; offene Punkte in die TODO, Plan per `git rm`.

## Entscheidungen

- Eigener Worktree mit Subagenten (Autor, 2026-11-28).
- Erst messen, dann kürzen; jede Verkürzung nur mit einer Mutante, die TLC danach noch findet (Hauptsitzung, 2026-11-28).
- Abo reicht für die Welle (Autor, 2026-11-28).

## Geprüft und nicht geprüft

- Geprüft: noch nichts.
- Nicht geprüft: welche Variable den Raum treibt; die Hebel sind Vermutungen (`TODO.md`, Punkt 11 (c)).
