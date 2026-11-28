# Plan: Der Zustandsraum des Modells wird kleiner, ohne dass es weniger findet

**Stand:** 2026-11-28 · Schritt 4 von 6 · als Nächstes: (b) mit dem bisherigen Modell vergleichen (unten); Varianten committet auf `model-size-cm` `d692d19b`, `model-size-snap` `271baf96`, `model-size-aud` `77ca34e4`, Skripte und Berichte in `labkit-evidence/2026-11-28-model-size/`

**Ziel.** Der Bau des Zustandsmodells (`docs/model/build.sh`) braucht weniger Zeit und Platte. Heute läuft `high-2runs-protocol` mit über 230 Mio. Zuständen und belegt dabei mehr als 11 GB; alle fünf Änderungsarten zusammen bei hohen Wiederholkosten liefen gar nicht durch (24 GB Platte voll).

**Fertig, wenn:** jede der fünf Prüfkonfigurationen weniger Zustände hat als vor dem Auftrag (Zahlen in `docs/model/check/`), alle Regeln weiter halten, und jede der drei Mutanten aus `docs/model/README.md` (Wächter auf den neuesten Lauf zurückgeschwächt) sowie je eine Mutante pro Verkürzung von TLC noch gefunden wird; `build.sh` Exit 0 auf dem Endstand.

**Grenzen.** Nur `docs/model/` (Modell, Konfigurationen, README, Ansichten). Am Code von labkit nichts. Keine Regel des Modells fällt weg oder wird gelockert. Die großen `high`-Konfigurationen laufen nie parallel (Platte); Subagenten prüfen nur an kleinen Konfigurationen.

## Schritte

1. ✓ Grundlage: die Modelländerung aus `model-align` (`AnalysisAudit` mit `--run`) zuerst als Kopie committet, damit die Hebel sofort starten (Autor, 2026-11-28); nach den Commits in `model-align` auf `60ef38a4` rebased, die Kopie fiel dabei weg (die Änderung ist `1a4a02af`). Die drei Hebel-Worktrees stehen noch auf der Kopie (`09d155a4`) mit gleichem Modelltext.
2. ✓ Messen (ein Subagent, nur lesend, in einer Kopie im Scratchpad): an `low-1run`, `low-1run-1edit` und `high-1run` die erreichbaren Zustände auf je eine Variable projizieren (TLC `-dump` oder eine VIEW je Variable) und zählen, welche Variable den Raum vervielfacht; dazu den Anteil des Commit-Schnappschusses `cm`.
3. ✓ Verkürzen (alle drei gebaut, ungeprüft auf je eigenem Branch committet; Zahlen unter Geprüft) (je Hebel ein Subagent in eigenem Worktree): (a) `cm` auf die Felder kürzen, die Regeln und Wächter lesen; (b) die weitergehende Form, die Regeln am Commit auf `Snap` prüft und von `cm` nur `reg`, `regVer`, `data` und zwei Merker behält — nur wenn die Merker jeden Rückweg treu abbilden (ein Wert, der zu seinem committeten Stand zurückkehrt: `report`, `Withdraw`, `reportReviewed`); (c) `aud` nur für den Antwortlauf führen oder `reviewOwed`/`reviewed` zusammenlegen. Verworfen: Zähler auf „gleich / geändert“ und Prüfung je Regel (siehe Geprüft). Die Subagenten committen nicht; jeder zeigt Zustände vorher/nachher an fünf kleinen Konfigurationen und die 30 Mutanten aus `labkit-evidence/2026-11-28-model-alignment-replay/mutate.py` auf `low` mit einem Lauf, vorher und nachher gleich gefunden. Jeder: Änderung, alle Regeln an den kleinen Konfigurationen, die drei Mutanten aus der README plus eine eigene, Zustandszahlen vorher/nachher.
4. ○ Vergleich mit dem bisherigen Modell, zuerst (b); Mutanten sind ergänzende Belege, kein Nachweis der Gleichwertigkeit (Zweitmeinung, vom Autor weitergegeben, 2026-11-28):
   - an den kleinen Konfigurationen die erreichbaren Zustände beider Modelle auf das projizieren, was beide haben (Arbeitsstand; der committete Stand, im verkürzten Modell aus den Merkern rekonstruiert): gleiche Mengen, oder jede Abweichung erklärt;
   - jede umformulierte Regel einzeln: gilt sie zu denselben Zeitpunkten wie vorher, auch nach späteren Änderungen des Arbeitsstands (der alte Wortlaut gilt in jedem Zustand für `cm`, der neue am Commit);
   - die zusätzlichen Commits von (b) („halten nichts Neues fest“) an den Zustandsmengen belegen;
   - ein unabhängiger Leser (Subagent, der den Hebel nicht gebaut hat) bekommt Modell-Diff und Vergleich.
   Trägt der Vergleich, (b) übernehmen; sonst (a) auf dieselbe Weise. (c) getrennt: fehlender Mutantenlauf (zwei Läufe, `{registration, code, data}`), und klären, was die Hilfsregel garantiert und warum der Wächter `Readable` keinen zulässigen Ablauf ausschließt.
5. ○ `build.sh` einmal allein auf dem Endstand; README („The full check and its limits“, Zahlen) nachziehen.
6. ○ Commits je Schritt; offene Punkte in die TODO, Plan per `git rm`.

## Entscheidungen

- Eigener Worktree mit Subagenten (Autor, 2026-11-28).
- Erst messen, dann kürzen; jede Verkürzung nur mit einer Mutante, die TLC danach noch findet (Hauptsitzung, 2026-11-28).
- Abo reicht für die Welle (Autor, 2026-11-28).
- Zuerst (b) gegen das bisherige Modell vergleichen, nur bei tragendem Vergleich übernehmen, sonst (a); (c) getrennt (Zweitmeinung, vom Autor weitergegeben, 2026-11-28; die Hauptsitzung stimmt zu).

## Geprüft und nicht geprüft

- Geprüft (Mess-Subagent, 2026-11-28; Tabellen `/Users/max/projects/labkit-evidence/2026-11-28-model-size/size-measure/stats/high-2runs-noedit.md:1` und die fünf daneben, Skript `/Users/max/projects/labkit-evidence/2026-11-28-model-size/size-measure/project.py:1`, Selbsttests: alle Spalten weg ergibt 1 Zustand, eine konstante Spalte Faktor 1,0, Zahl der Zustände gleich der von TLC): Faktor = Zustände geteilt durch Zustände ohne diese Variable. Zwei Variablen treiben die Größe: `cm` mit Faktor 10,7–20,6 bei einem Lauf und 47–74 bei zwei, `aud` mit 2,6–3,4 und 7,2–11,3; `report` 1,5–2,0. Der zweite Lauf vergrößert den Faktor von `cm` um das 3,6- bis 4,8-fache. Kein Regel liest `preflight`, `preAt`, `named`, `first.set` oder die Datensätze anderer als des übernommenen Laufs aus `cm`; nur die Vergleiche ganzer Datensätze (Zeilen 150 und 388) tun es.
- Geschätzt aus Projektionen, nicht an verkürzten Modellen gezählt: (a) 6- bis 9-mal weniger Zustände bei zwei Läufen; (b) 25- bis 35-mal; Zähler auf „gleich / geändert“ 1,0–1,35 (bei `MaxEdits = 1` haben sie ohnehin nur zwei Werte); Prüfung je Regel ändert die Zahl der Zustände nicht und die Zeit nicht messbar (18 s gegen 17 s).
- Hebel-Berichte (Subagenten, nicht von der Hauptsitzung nachgerechnet), Zustände an `low-2runs-1edit3` (vorher 1 169 511): (a) 151 343, alle 14 Regeln halten, die 24 brechenden Mutanten brechen dieselbe Regel; weicht ab: eine Änderung nur an den Preflight-Vermerken oder am Datensatz eines nicht übernommenen Laufs zählt nicht mehr als „Bereich geändert“. (b) 39 419, Regeln umformuliert als „Hook lässt durch ⇒ Tatsache gilt im Arbeitsstand“, alle Mutanten gleich; erlaubt zusätzlich Commits, die nichts Neues festhalten. (c) 151 078, ein Audit-Datensatz fällt weg, sobald sein Lauf nie mehr übernommen werden kann; Mutanten bei einem Lauf und bei zwei Läufen mit `{area data, claim}` gleich, bei zwei Läufen mit `{registration, code, data}` nur 6 von 40 „vorher“ gelaufen (Platte); die eigene Mutante (ohne den neuen Wächter `Readable`) findet keine der 14 Regeln, nur eine Hilfsregel — zu klären, bevor (c) übernommen wird.
- Nicht gemessen: Änderungsarten „claim“ und „area data“, der explorative Typ, die großen Konfigurationen des Repos, ein tatsächlich verkürztes Modell.
- Ausgangspunkt, der Bau mit `--run` auf `model-align` (`1a4a02af`, `build.sh` Exit 0, rund drei Stunden): `high-2runs-*` 250 bis 342 Mio. Zustände (vorher 124 bis 162 Mio.), `low-2runs` 15,4 Mio., `low-2runs-exploratory` 18,2 Mio.
