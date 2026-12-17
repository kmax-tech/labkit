# Plan: labkit hält nur die Aufzeichnung eines Laufs hart

**Stand:** 2026-12-17, Ende der Sitzung · Schritt 5 von 14 ist der nächste (TLA-Modell des Vertrags), er wartet auf niemanden · Grundlage, Vertrag und Vorgehen sind im Gespräch entschieden (19 Punkte unter „Entschieden“) · der Versuch, den Plan zu widerlegen, ist abgeschlossen · auf dem Branch `core` (Worktree `labkit-core` neben dem Repo) liegt ein erstes Modul, `labkit/core/record.py`, Commit `3fe3017e`; es schreibt Ausgaben noch nicht in den Laufordner (Entschieden 17) · drei Entscheidungen des Autors sind offen (unten). Der frühere Plan mit acht Abweichungen und Pflichtbegründung ruht: [`earlier-plan.md`](earlier-plan.md).

## Ziel

labkit soll den wissenschaftlichen Mindeststandard halten: beschreiben, was gemessen wird, messen, und später noch wissen, was gemessen wurde und warum. Das heutige labkit sperrt an vielen Stellen und hat 21 Auswege aus diesen Sperren; bei 82 493 Zeilen ist es für einen Menschen nicht mehr zu überblicken, und im Labor zum ArgMining-Paper hielt das Sperren die Arbeit auf. Der frühere Entwurf (ein Weg mit acht nummerierten Abweichungen, je mit Pflichtbegründung) war dem Autor wieder zu verwickelt.

Die Grundlage sind drei Schichten ([Übersicht](overview.md)):

| Schicht                | Was sie ist                                                                                                                   | Wie hart                                                 |
|------------------------|-------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| 1. Die Aufzeichnung    | Jeder Lauf speichert Commit, Konfiguration, Eingaben, Ausgaben und Warnungen; ein gespeicherter Lauf ändert sich nie.         | hart: Eine Zahl ohne aufgezeichneten Lauf gibt es nicht. |
| 2. Der Aufbau          | Jeder Bereich (ein Experiment-Ordner) sieht gleich aus: Protokoll, Konfiguration, Code in fester Form, Läufe an festem Ort.   | eine Vorlage, keine Sperre                               |
| 3. Strenger auf Wunsch | Kriterien vorher festlegen, auf zurückgelegten Daten testen, einen Agenten den Code gegen das Protokoll lesen lassen (Audit). | freiwillig; sperrt nie                                   |

**Fertig, wenn:** (a) ein neuer Lauf mit dem Kern geschrieben und eine Zahl samt Herkunft und Warnungen daraus abgefragt ist; (b) eine nachträgliche Änderung an Zahl, Ausgabe, Codeaufzeichnung oder Warnung bei der Abfrage auffällt; (c) ein echter Bereich aus einem Labor mit dem Kern läuft; (d) die Vorlage einen neuen Bereich anlegt; (e) der Bruch in `CHANGELOG.md` angekündigt ist und die ganze Testsuite des Kerns grün ist.

## Entschieden

Alle Punkte vom Autor am 17.12. im Gespräch; wo Codex eine Zweitmeinung gab, ist das vermerkt.

1. **Nur die Aufzeichnung ist hart.** labkit zeichnet auf und warnt. Ein Audit ist eine Rückmeldung vor dem Lauf mit einer festen Frage (tut der Code, was das Protokoll sagt?), kein Befund sperrt. Der nächste Schritt (`labkit-next`) bleibt als Hilfe, der man nicht folgen muss. Begründungen sind freie Notizen im Protokoll, nie Pflicht.
2. **Wiederholen ist normal.** Wer neu misst, schreibt ins Protokoll, warum, committet und lässt neu laufen; der alte Lauf bleibt. Eine spätere Änderung am Code berührt keine frühere Zahl.
3. **Nichts wird erneut ausgeführt.** Es genügt zu wissen, welcher Code mit welcher Konfiguration und welchen Eingaben eine Zahl erzeugt hat; labkit vergleicht Prüfsummen.
4. **Die Prüfsumme einer Eingabe ist die feste Aussage** (nach Codex' Zweitmeinung zu neun Möglichkeiten). Den Lauf, der eine Eingabe geschrieben hat, liest labkit aus dem Pfad (auch über einen Link), oder der Autor nennt Bereich und Lauf; sonst steht „Herkunft nicht angegeben“. Keine Suche über das Repo, nie „der letzte“ oder „der früheste“ ([Vertrag](record.md), Abschnitt 4).
5. **Geänderte Daten warnen.** Ein Datensatz wird mit seiner Prüfsumme eingetragen; weicht sie später ab, ist das eine Warnung, und der Lauf startet. Geänderte Daten sind ein neuer Datensatz.
6. **Duplikate zwischen Datenteilen warnen.** Die Prüfung, ob dieselbe Kennung in zwei getrennten Teilen steht (etwa `train` und `test`), ist ein eigener Schritt am Datensatz vor der Arbeit. Der Autor nimmt den Befund an und arbeitet weiter; sie verweigert keinen Lauf.
7. **Warnungen gehören zur Aufzeichnung.** Jede Warnung eines Laufs steht im Laufordner, ist von der Prüfsumme des Laufs gedeckt und erscheint bei der Abfrage neben der Zahl ([Vertrag](record.md), Abschnitt 5).
8. **Eine Prüfsumme je Lauf** über alles, was die Aufzeichnung hält. Sie zeigt, dass die Aufzeichnung unverändert ist, nicht, dass der Lauf stattfand oder richtig rechnete (nach Codex' Zweitmeinung; [Vertrag](record.md), Abschnitt 7).
9. **Der Kern entsteht durch Herüberholen** der brauchbaren Teile, nicht durch Abbau von innen und nicht durch Neuschreiben.
10. **Es gibt nur ein labkit.** Der Kern ist die nächste Version, kein zweites Paket. Er wächst auf dem Branch `core` (Worktree `labkit-core` neben dem Repo) und kommt als ein angekündigter, großer Bruch nach `main`. Bestehende Labore behalten ihre festgehaltene Version.
11. **Die Dateien des Laufordners können bleiben, der Feldsatz nicht** (nach Codex' Zweitmeinung): Der heutige Startsatz verlangt Felder, die nur die Sperren brauchen. Der Kern bekommt einen eigenen kleinen Feldsatz und liest alte Laufordner nicht.
12. **Zwei Stufen: Warnung und Fehler.** Eine Warnung hält nie einen Lauf auf; sie steht in der Aufzeichnung und neben der Zahl. Mit ihr umzugehen gehört zur wissenschaftlichen Sorgfalt, nicht zu labkit. Ein Fehler ist nur, was die Aufzeichnung selbst unmöglich oder unwahr macht; beim Start sind das vier Fälle ([Vertrag](record.md), Abschnitt 5; die heutigen Fälle in der [Note](../../notes/2026-12-17-record-against-todays-labkit.md)).
13. **Die Übergangsregel für öffentliche Namen ist für diesen Bruch einmal ausgesetzt** (`docs/architecture.md`, „Public API“): keine Zwischenversion, in der die alte Form noch läuft und warnt. Labore wechseln in einem Schritt oder bleiben auf ihrer festgehaltenen Version; der Bruch-Release sagt das in `CHANGELOG.md` und im Text der Regel.
14. **Ein Lauf kann den Lauf nennen, den er ablöst**, mit einer freien Notiz; beides freiwillig. Die Abfrage zeigt den abgelösten Lauf mit seinen Warnungen; eine Warnung, die der neue Lauf nicht mehr trägt, gilt als behoben. labkit leitet das aus den beiden Aufzeichnungen ab, der alte Lauf wird nicht angefasst ([Vertrag](record.md), Abschnitt 6).
15. **Kein Schritt, der eine Warnung annimmt** (Autor, 17.12., auf Rat von Codex und der Sitzung: Die Begründung steht im Protokoll, und damit arbeitet er weiter). Eine Warnung besteht oder ist im ablösenden Lauf behoben. Eine gewollte Warnung, etwa absichtlich überlappende Datenteile, erklärt das Protokoll; sie bleibt sichtbar und ist keine unerledigte Pflicht.
16. **Der Vertrag kommt mit sechs Begriffen aus** (Codex' Lesung): Lauf, Aufzeichnung, Datei, Zahl, Warnung, Prüfsumme. Der schreibende und der abgelöste Lauf sind zwei Verweise auf Läufe, keine eigenen Dinge; ein Fehler heißt nur, dass labkit keine wahre Aufzeichnung schreiben kann.
17. **Ein Lauf schreibt seine Ausgaben in den eigenen Laufordner** (Autor, 17.12., wie Codex' Rat): Kein Lauf überschreibt einen anderen, und der schreibende Lauf einer Ausgabe steht im Pfad. Gegen den Platzbedarf räumt der Autor auf: Läufe, die nur Testen und Probieren waren, löscht er als ganze Laufordner. Das ändert keine Aufzeichnung; zu einem gelöschten Lauf gibt es keine Zahl mehr, und ein Verweis auf ihn sagt, dass der Lauf nicht mehr vorliegt ([Vertrag](record.md), Abschnitt 3).
18. **Fortsetzen ist ein neuer Lauf** (Autor, 17.12., wie Codex' Rat): Er nimmt den alten Stand als Eingabe, übernimmt die vorhandene Arbeit, rechnet nur das Fehlende und schreibt eine vollständige eigene Fassung. Die Zählung, welcher Lauf welche Zeile schrieb, entfällt. Hat der Vorgänger kein Ende, trägt der neue Lauf eine Warnung, weil dessen Ausgabe nicht bestätigt werden kann.
19. **Kein fester Verweis auf den neuesten Lauf, dafür eine Abfrage** (Autor, 17.12., wie Codex' Rat): „neuester fertiger Lauf dieses Skripts in diesem Bereich“ gibt den konkreten Lauf und seinen Pfad zurück; sie wird früh gebaut. Wer festhalten will, auf welchem Lauf etwas beruht, nennt statt „neuester“ einen bestimmten Lauf (Bereich und Kennung). In beiden Fällen steht der gewählte Lauf als Eingabe in der Aufzeichnung.

Absichtliche Manipulation von labkit, Aufzeichnung oder Git-Geschichte liegt außerhalb der Zusage.

## Schritte

Zeichen: ✓ geprüft oder vom Autor entschieden · → Entwurf liegt vor · ○ offen.

1. ✓ Grundlage in drei Schichten: [Übersicht](overview.md), mit Glossar und Bild ([`overview.html`](overview.html)). Im Gespräch entschieden; die Seite selbst hat der Autor noch nicht gegengelesen.
2. → Vertrag der Aufzeichnung: [`record.md`](record.md), nach Codex' Lesung auf Klarheit neu geordnet (acht Abschnitte, jeder braucht nur die davor); der Vergleich mit dem heutigen labkit steht in einer [Note](../../notes/2026-12-17-record-against-todays-labkit.md). Eingaben, Warnungen und Prüfsumme sind entschieden; der Feldsatz des Startsatzes ist offen (Entscheidung 1 unten).
3. → Grobe Bestandsaufnahme: [Note](../../notes/2026-12-17-coarse-inventory.md). Aufzeichnung, Aufbau und Laufmechanik sind 26 % des Pakets; 43 % sind Sperren, Auswege, Entscheidungen und Reviews ohne Fall im einfachen Modell. Zugeordnet nach dem ersten Satz jedes Modul-Docstrings, ohne den Code zu lesen.
4. ✓ Versuch, den Plan zu widerlegen (Vorschlag von Codex): Der Plan hielt, der Vertrag bekam vier Berichtigungen, eine davon ist offen (Entscheidung 4 unten).
   1. ✓ Lesen: Ein Leser von 90 Zeilen ohne labkit-Importe liest aus zwei echten Laufordnern (labkit 0.122.0) Zahl, Lauf, Commit, Eingaben und den schreibenden Lauf, auch über Bereiche ([Note](../../notes/2026-12-17-core-read-probe.md)).
   2. ✓ Schreiben, auf `core`: `labkit/core/record.py` schreibt einen Lauf nach dem Vertrag und beantwortet die Abfrage einer Zahl; eine spätere Änderung an Zahl, Codeaufzeichnung, Warnung oder Ausgabe wird verweigert und die Datei genannt ([Note](../../notes/2026-12-17-core-write-probe.md)). 25 Tests, zehn absichtlich gebrochene Prüfungen je mit rotem Test, eine unabhängige Lesung mit neun Befunden, alle eingearbeitet.
5. ○ Ein kleines TLA-Modell des Vertrags der Aufzeichnung, bevor weiter gebaut wird (Autor, 17.12.). Das vorhandene Modell ([`model/PathNumber.tla`](model/PathNumber.tla)) beschreibt den früheren Entwurf und ruht; der neue Vertrag ist nicht modelliert. Aktionen: Lauf starten, Warnung eintragen, beenden, abbrechen, ablösen, fortsetzen, Laufordner löschen, Aufzeichnung oder Ausgabe von außen ändern, Zahl abfragen. Zu prüfen: Eine Zahl geht nur heraus, wenn der Lauf beendet, vorhanden und unverändert ist; keine Aktion von labkit ändert eine fertige Aufzeichnung; eine Warnung verhindert weder Start noch Ende noch Abfrage; „behoben“ folgt allein aus den beiden Aufzeichnungen; ein Verweis auf einen gelöschten oder nicht beendeten Lauf gilt nie als bestätigt. Je Eigenschaft ein Lauf mit eingebautem Fehler, der sie verletzt, damit die Prüfung nachweislich greift. Danach `labkit/core/record.py` gegen das Modell lesen.
6. ○ Auf `core` nachziehen: Ausgaben in den Laufordner (Entschieden 17; die Prüfung der Ausgabedateien fällt dann mit der Prüfung der Aufzeichnung zusammen); ein Befehl, der Laufordner löscht und vorher zeigt, welche Läufe andere noch nennen; die Abfrage des neuesten fertigen Laufs (Entschieden 19).
7. ○ Eine Seite mit den vier oder fünf Befehlen des Kerns: wie man ihn benutzt, bevor mehr Code entsteht.
8. ○ Herüberholen: Lesen eines Laufs, Prüfsummen, Modellaufrufe und Cache; das Schreiben eines Laufs klein neu, weil es heute 56 Module mitzieht (Bestandsaufnahme, „What the core imports“).
9. ○ Prüfsumme des Laufs, Warnungen und die Abfrage einer Zahl.
10. ○ Datensatz eintragen und prüfen (Prüfsumme, Duplikate zwischen Teilen), als Warnungen.
11. ○ An einem echten Bereich ausprobieren.
12. ○ Vorlage für einen Bereich.
13. ○ Freiwillige Schicht: Audit als Rückmeldung, nächster Schritt als Hilfe.
14. ○ Bruch nach `main`, ohne Zwischenversion (Entschieden 13). Dazu gehört (Codex' Zweitmeinung): der Eintrag „Breaking“ in `CHANGELOG.md` mit der letzten Version, die alte Läufe liest, und den konkreten Änderungen für ein Labor, das wechselt; die einmalige Ausnahme im Text der Regel (`docs/architecture.md`, „Public API“) und in `AGENTS.md`; die Tabellen der öffentlichen Namen und ihre Tests (`tests/test_public_api.py`) bewusst nachziehen, nicht pauschal entfernen; in einem wechselnden Labor Pin, Lockdatei, Hooks und gestempelte Regeln zusammen (`docs/student-repos.md`); die Doku des Repos, die ganze Testsuite, eine unabhängige Lesung des Diffs.

## Offene Entscheidungen

1. **Feldsatz des Startsatzes.** Die Leseprobe brauchte 4 von 24 Feldern. Welche der übrigen bleiben (einige beschreiben die Umgebung), entscheidet sich mit Schritt 4.2.
2. **Fakten der freiwilligen Schicht.** Welche Fakten labkit auf dem strengeren Weg zur Zahl nennt; Vorschlag der Sitzung: ob der Plan vor dem Lauf stand, ob ein früherer Lauf die Testdaten gelesen hat, wie viele Testläufe es gab. Damit auch: welche Zeilen der ruhenden [Regeltabelle](rules.md) als Fakten wiederkommen.
3. **Das eingereichte FORGE-Paper.** Es beschreibt das strenge labkit, und seine Messung (2 von 9 gegen 8 von 9 Versuche mit ungedeckter zentraler Aussage) gilt nur dafür. Offen ist ein Satz im Ausblick der Druckfassung und ob das einfache Modell unter Ergebnisdruck neu gemessen wird; ein Experiment ist nicht geplant. Die Überlegungen dazu stehen im [früheren Plan](earlier-plan.md), offene Punkte 3 und 5.4.


## Geprüft und nicht geprüft

- Geprüft: die Leseprobe an zwei Läufen eines Labors, mit Gegenprobe an einer geänderten und einer fehlenden Datei (Skript und Ausgabe im Beleg-Repo unter `2026-12-17-core-read-probe/`). Codex hat die Zählung der Importe selbst nachgerechnet und kam auf dieselben Zahlen.
- Geprüft: die Schreibprobe (25 Tests, Gegenproben, ein Demo-Bereich mit zwei Läufen, unabhängige Lesung).
- Nicht geprüft: Der neue Vertrag ist nicht als Modell geprüft, nur durch Tests des Moduls. Der Kern ist ein Modul; an einem Bereich eines Labors lief er noch nicht. Ob die Module der Aufzeichnung ohne den Rest laufen, ist nur aus den Importzeilen gezählt. Die Tests (102 929 Zeilen) sind nicht zugeordnet. Kein Lauf mit nicht committeten Änderungen, Code aus einem zweiten Repo oder Binärdatei war in der Probe. Was die neue Fassung unter Ergebnisdruck bewirkt, ist nicht gemessen.

## Früherer Entwurf

Vom 15. bis 17.12. entstand ein Entwurf mit zwei Wegen, vier Stationen und acht Abweichungen, geprüft mit einem TLA-Modell, 42 Szenarien in fünf Lesungen und einem Red Team. Er ruht: [früherer Plan](earlier-plan.md) mit allen Entscheidungen und offenen Punkten, [Regeltabelle](rules.md), [Szenarien](scenarios/catalogue.md), [Modell](model/), [Lesungen](readings/README.md). Seine Sperren gelten nicht mehr; was davon als Fakt der freiwilligen Schicht wiederkommt, ist die offene Entscheidung 2.
