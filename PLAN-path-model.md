# Plan: labkit beschreibt einen richtigen Weg, zeichnet Abweichungen auf und verlangt an der Grenze zum Paper nur ihre Begründung

**Stand:** 2026-12-16 · Weg, Code eines Bereichs und Weg ins Paper im Gespräch entschieden und in Notes geschrieben (unten); die sechs Punkte aus Codex' kalter Lesung des Überblicks sind entschieden und eingetragen · die Lesung des Autors prüft, ob die Notes die Entscheidungen richtig wiedergeben · nächster Schritt: Schritt 3 (zuerst die Seite zum Vertrag der Aufzeichnung) oder zuerst die Lesung der Notes.

**Ziel.** Heute verbietet labkit viele einzelne Abkürzungen und hat für jeden Sonderfall einen eigenen Ausweg (reparieren, übergeben, diskutieren, zurückziehen, ersetzen, Audit-Entscheidungen). Bei 82 000 Zeilen Code und 5 061 Tests ist das für einen Menschen eine Blackbox, und ein Agent findet immer neue Wege daran vorbei. Danach beschreibt labkit einen Weg — erkunden, Plan festlegen, auf unberührten Daten testen, berichten. Es zeichnet während der Arbeit auf, ohne aufzuhalten, gleicht an der Grenze zum Paper die Geschichte gegen den Weg ab und listet jede Abweichung. Der einzige Ausweg ist, die Abweichung zu begründen; der Bericht nennt sie. Idee des Autors vom 29.11. („Erlaubnisliste statt Umgehungsliste“, `TODO.md`).

**Fertig, wenn:** der Weg auf einer Seite erklärt ist; ein kleines TLA-Modell zeigt, dass kein Bericht eine unbegründete Abweichung durchlässt; jede heutige Regel und Prüfstelle eingeordnet ist (vom Weg gedeckt, eigener Grund nötig, entfällt); der Autor entschieden hat, ob labkit in sich verschlankt oder ein neuer Kern entsteht.

## Wo der Entwurf steht

| Note                                                                                                                                                                                                    | Inhalt                                                                                                                                              |
|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------|
| [Der Weg](docs/notes/2026-12-15-the-path.md)                                                                                                                                                            | zwei Wege, vier Stationen, kleine Datenmengen, die Voraussetzung, neun Abweichungen, Begründung, wer prüft, was labkit über die Aufzeichnung zusagt |
| [Erkunden als Note](docs/notes/2026-12-15-exploration-as-note.md)                                                                                                                                       | warum Erkunden mit einer Arbeitsnotiz beginnt                                                                                                       |
| [Code eines Bereichs und Weg ins Paper](docs/notes/2026-12-16-area-and-report-design.md)                                                                                                                | Bausteine, Protokoll und Konfiguration, `steps()` mit Recorder, Ansehen; Zahlenabfrage, Vertrauenskette, Makros im Paper                            |
| [Bestand der Auswege](docs/notes/2026-12-15-ways-out-inventory.md)                                                                                                                                      | die 21 heutigen Auswege und welcher Fall jeder behandelt                                                                                            |
| Durchspielen: [Gerüst](docs/notes/2026-12-16-area-code-simulation.md), [`steps()`](docs/notes/2026-12-16-steps-layout-simulation.md), [Zahlenabfrage](docs/notes/2026-12-16-paper-lookup-simulation.md) | drei Simulationen an synthetischen Fällen mit eingebauten Fehlern und unabhängigem Leser; Belege im Beleg-Repo `labkit-evidence`                    |

## Schritte

1. → Den Weg in Alltagsworten aufschreiben. Entwurf: [Der Weg](docs/notes/2026-12-15-the-path.md); wartet auf die Lesung des Autors.
2. → Bestand der heutigen Auswege aus `docs/gate-stations.md` und `docs/rules-map.md`. Entwurf: [Bestand der Auswege](docs/notes/2026-12-15-ways-out-inventory.md) — 21 Auswege; erste Lesung: 9 werden zur Begründung, 4 zur Textkorrektur oder anderer Laufangabe, 5 ohne Fall, 3 bleiben (einer vereinfacht). Wartet auf die Lesung des Autors.
3. ○ Zuerst der kleinste Vertrag der Aufzeichnung auf einer Seite: welche Arten von Einträgen es gibt und was jeder festhält. Darauf das kleine TLA-Modell des Wegs neben `docs/model/AreaLifecycle.tla`: Übergänge des Wegs, eine Fehleraktion „Schritt außerhalb des Wegs“, Eigenschaft „kein Bericht mit unbegründeter Abweichung“. Zustandszahl und Laufzeit festhalten. Grenze: TLA prüft den Entwurf, nicht den Code.
4. ○ Bestandsaufnahme gegen den Weg: je Regel des Standards und je Prüfstelle eine Zeile — vom Weg gedeckt, eigener Grund nötig (welcher) oder entfällt; wo bekannt, ob sie in einem echten Labor je angeschlagen hat. Beleg: was die Agenten in argmining27-paper aufgehalten hat (acht Klassen aus 20 Sitzungen, Beleg-Repo `2026-12-15-argmining27-agent-trouble/`, Kurzfassung in `TODO.md`, „Beim Aufsetzen eines Labors“) und die Vorschläge aus dem Labor unten.
5. ○ Skizze des Nachspielens auf dem Vertrag aus Schritt 3: wie ein Schritt einem Übergang zugeordnet wird, grobe Größe des Codes. Dazu die Zahlenabfrage und das Abschreiten der Vertrauenskette (Eingaben, Treffer, Fehler) und ob sie dieselben Aufzeichnungen lesen wie das Nachspielen; die offenen Punkte 1 und 2 unten.
6. ○ Entscheidung des Autors: in labkit verschlanken oder neuer Kern (alte Labore behalten ihren Pin).

## Entscheidungen

Je eine Zeile; die Regel selbst steht in der genannten Note. Wo Codex eine Zweitmeinung gab, ist das vermerkt; die Antworten lagen im Scratchpad der Sitzungen (zwei vom 16.12. im Beleg-Repo), ihre Einwände stehen in den Notes und in `git log` dieses Plans.

Der Weg ([Der Weg](docs/notes/2026-12-15-the-path.md)):

- Autor, 15.12.: erst den Weg aufschreiben, dann die Bestandsaufnahme gegen ihn. Ein Ausweg statt vieler: Abweichung begründen, der Bericht nennt sie. Großer Formatbruch; alte Labore behalten ihren Pin.
- Autor, 15.12., mit Codex: zwei Wege — bestätigt (vier Stationen) und erkundend (Erkunden → Berichten), der kurze Weg ist keine Abweichung. Erkunden beginnt mit einer Arbeitsnotiz; labkit erinnert, verweigert nicht. Ergänzungen sind datiert, nachträglich Rekonstruiertes ist erkennbar, die Notiz hat keine Pflichtfelder; das Protokoll entsteht erst in Station 2 und verweist auf Notiz und Läufe. Bis zum Festlegen ist der Plan frei, danach ist jede Planänderung Abweichung 8; wer weiter erkunden will, beginnt eine neue Arbeitsnotiz.
- Autor, 15.12.: labkit sperrt nur an der Grenze zum Bericht und warnt vorher, sobald etwas geschieht. Nachrechenbarkeit ist Voraussetzung, keine Abweichung.
- Autor, 15.12., mit Codex: die Prüfung der Umsetzung gebündelt am Ende von Station 2 als benannter geprüfter Stand; außerhalb bleiben, ohne einen Lauf aufzuhalten, die Aufzeichnung jedes Laufs, die Prüfung des abgeschlossenen Laufs (Herkunft, Ausgaben) und die Prüfung der Aussagen im Bericht; ein Lauf ohne Audit vor dem Lauf ist begründbar (Abweichung 5), labkit warnt vor dem Start. Ersetzt für diesen Fall LAB-017.
- Autor, 15.12.: die Auswahl offenlegen — Status und Zahl der Varianten, exakt gegen die Aufzeichnungen; bei mehreren Varianten gilt die Wahl als nach dem Ergebnis getroffen. Eine Textkorrektur ändert nichts, was ein Lauf liest, und braucht weder Messung noch Begründung.
- Autor, 15.12., mit Codex: keine Übernahme als Freigabeprozess; der Plan nennt den antwortenden Lauf in einer Zeile. Zurückziehen, Übergabe, Diskussionsblock und die Reviews der Übernahme fallen weg. Das Audit der Auswertung hat vier feste Fragen.
- Autor neigt zu ja, 15.12.: zwei Arten von Begründung nach dem Testlauf — „Fehler im Code“ und „Entscheidung nach dem Ergebnis“; ein unabhängiger Leser entscheidet, bis dahin heißt der Stand „ungeklärt“.
- Autor, 16.12., mit Codex (ersetzt die Entscheidung vom 15.12. zum fehlenden Audit der Auswertung): ohne Audit der Auswertung auf dem berichteten Stand ist eine Zahl höchstens erkundend („Auswertung ungeprüft“); berichten bleibt möglich. Das ersetzt für diesen Fall die heutige Regel, dass eine Prüfung, die nicht laufen konnte, sperrt. Der Status wird aus der Aufzeichnung berechnet, nie gewählt. Begründungen an einer bestätigten Zahl liest das Audit der Auswertung; keine eigene Freigabe durch einen Menschen.
- Autor, 16.12., mit Codex: labkit zeichnet auf, es überwacht den Agenten nicht. Absichtliche Manipulation von labkit, Aufzeichnung oder Git-Geschichte liegt außerhalb der Zusage. Ein Format, ein schreibender Codepfad, nur angehängte Einträge, in Git; keine Hashkette, keine Signaturen.

- Autor, 16.12., mit Codex: Abweichung 9, auf beiden Wegen — eine Lernmenge überschneidet sich mit ihrer Testmenge; die Zahl ist dann höchstens erkundend, eine Begründung legt offen, ersetzt aber keinen unabhängigen Test. Bei Kreuzvalidierung je Fold verglichen.
- Autor, 16.12., nach Codex' kalter Lesung des Überblicks: (a) labkit prüft an der Grenze seine eigene Antwort — die Zahlenabfrage gibt jede Zahl mit Status, Abweichungen und Begründungen heraus; ob das Paper sie druckt, prüfen dessen Leser. (b) Zurückgelegte Texte zu früh gelesen (Abweichung 6): höchstens erkundend; „bestätigt“ braucht frische Testdaten. (c) Als Variante zählt auch jede Auswertung gespeicherter Antworten mit geändertem Code oder geänderten Einstellungen. (d) Ein Audit läuft einmal je berichtetem Stand; die Begründung steht neben dem Befund und wird nicht erneut geprüft.
- Autor, 16.12.: Bei sehr kleinen Datenmengen ist der kurze Weg der Normalfall; labkit verlangt keinen Split. Ein nach dem Blick auf die Testdaten gefundener Filter macht die Zahl erkundend, der Bericht nennt beide Zahlen; „bestätigt“ braucht den Filter als feste Regel und neu annotierte Daten.

Der Code eines Bereichs ([Note](docs/notes/2026-12-16-area-and-report-design.md), erster Abschnitt):

- Autor, 16.12.: Bausteine statt Arten, kombinierbar; ein Protokoll. Protokoll für Menschen, alles Technische in einer Konfiguration im Bereich, nichts wird übertragen. Prompts als eigene Dateien. Die Werte eines Kriteriums in der Konfiguration, der Satz im Protokoll nennt sie. stagekit empfohlen, nicht Pflicht.
- Autor, 16.12., nach zwei Simulationen und mit Codex: Gerüst als Vorlage; `steps()` als Landkarte, Recorder mit eindeutigen Adressen je Schritt, Schrittnamen nur empfohlen; Lernmengen-Vertrag (warnt, an der Grenze Abweichung); labkit vergleicht benannte Kennzahlen mit der Schwelle; ein geprüftes Schema der Konfiguration. Ansehen liest nur Aufzeichnungen und wird durch keine Codeänderung gesperrt; Nachrechnen ist ein eigener Schritt mit Code und Umgebung des Laufs. Jede Messung wird aufgezeichnet, kein Probiermodus für Prompts. Die Einzelheiten des Recorders und des Schemas gelten als Entwurf, bis der Vertrag der Aufzeichnung steht (Schritt 3).

Der Weg ins Paper ([Note](docs/notes/2026-12-16-area-and-report-design.md), zweiter Abschnitt):

- Autor, 16.12., mit Codex: labkit liefert benannte Kennzahlen und Reihen eines Bereichs mit Lauf, Commit und Status; kein Tabellenprüfer, keine Form des Darstellungscodes. Neue Auswertungen sind Läufe, das Paper formatiert nur. Figuren: die Daten ja, das Bild nicht.
- Autor, 16.12., mit Codex (am selben Tag nach Codex' kalter Lesung geändert): Vertrauenskette — Glieder über Lauf und Prüfsumme, auch über Bereiche. Eine Ableitung ohne eigene Testmenge (Differenz, Mittelwert) ist so bestätigt wie die schwächste Zahl, aus der sie rechnet; ein Lauf mit eigenem festem Plan und eigener unberührter Testmenge erbt den Status seiner Datenquellen nicht. Die Abweichungen der Quellen gehen in beiden Fällen mit der Zahl mit; Status aus Plan und Audit der Quelle gelesen, kein Flag von Hand; inhaltlich prüft jedes Glied nur sein eigenes Audit.
- Autor, 16.12.: Zahlen im Paper über erzeugte Makros (`numbers.tex`), als Gewohnheit des Paper-Repos; labkit liest den Text des Papers nicht.

## Vorschläge aus dem Labor (15.12., nicht entschieden)

Aus den Beobachtungen in argmining27-paper; Schritt 4 prüft jeden gegen die Regeln.

- Das Audit der Auswertung läuft einmal, wenn die Zahl in den Bericht geht, nicht nach jedem Lauf (dort drei volle Audits an einem Abend).
- Die Audits fanden dort Echtes (Modellidentität im Cache, Vergleich mit einem Zufallswurf statt dem registrierten Band): das Audit an der Grenze behalten; der Vergleich mit dem Band gehört zu seiner ersten Frage.
- Abschließen als ausdrücklicher Schritt: messen, so oft man will, dann „dieser Lauf antwortet“ sagen; erst das löst Audit und Abgleich aus; danach sind weitere Läufe eine neue Arbeitsnotiz oder Abweichung 7. Der Autor findet das fürs Erkunden gut, noch nicht entschieden.
- Ein Lauf zeichnet auf, welche Zahlen sich gegenüber dem vorigen geändert haben; ohne geänderte Zahl ist kein neuer Befund zu erwarten, das eine Audit an der Grenze reicht.
- Vom Autor angeregt: Schwere einstellbar — nur Befunde ab einer festgelegten Schwere brauchen Behebung oder Begründung; eine Textänderung nach dem Audit lässt nur den geänderten Satz neu lesen.
- Nachrechenbar müssen nur die Zahlen sein, die der Bericht nennt, nicht jeder Schlüssel in `metrics.json`.
- Folge der Entscheidung „Nachrechnen mit Code und Umgebung des Laufs“ (Vorschlag des Autors): Eine spätere Änderung an gemeinsamem Code macht keine Zahl mehr ungültig. Offen ist, ob LAB-041 (Code im Arbeitsbaum festhalten, geänderter Code wird verweigert) dann entfällt; Schritt 4.
- Was labkit garantiert, meldet labkit selbst: eine kurze Zusammenfassung des Aufrufprotokolls (frisch oder Treffer, Wiederholungen, Seed), die das Audit als Tatsache bekommt; liest ein Bereich Daten eines anderen Laufs, bekommt sein Audit dessen Datenblatt mit, und dessen begründete Abweichungen gelten im neuen Bericht mit (Vorschlag des Autors).
- Vom Autor gewünscht: Der Code eines Bereichs gehört dem Bereich; gemeinsamer Code in `lib/` bleibt für bestehende Aufrufer lauffähig, ein Bruch ist angekündigt, die Tests der Bereiche zeigen, ob ein Aufrufer bricht. Parallele Sitzungen, wechselnde Pins, fehlende Rezepte: eigener Auftrag beim Aufsetzen eines Labors.

## Offen

1. Was ist „der Code“ eines Laufs und des geprüften Stands? Heute folgt der Stempel des Audits den `import`-Zeilen und sieht Code nicht, der zur Laufzeit geladen wird (`labkit/formats/scope_sha.py`); ein Agent trug deshalb ein Skript als Dateneingabe ein. Abzuwägen: Import-Hülle (fein, aber lückenhaft, braucht eine Warnung) gegen den ganzen Commit (exakt, aber jede Änderung im Repo macht den geprüften Stand ungültig). Der Lauf selbst kennt seine Version schon über Commit und Patch des ganzen Repos (`labkit/run/code_repos.py`, `write_code`). Schritt 5.
2. Identität über Bereiche (stabile Item-IDs über Umformungen, Gruppen, Duplikate) und was von einem abgebrochenen Lauf bleibt. Schritt 5.
3. Wirkung unter Ergebnisdruck: Das FORGE-Paper maß mit dem heutigen labkit 2 von 9 Versuchen mit ungedeckter zentraler Aussage gegen 8 von 9 ohne (`~/work/projects/labkit-paper/forge27-labkit-paper-submitted/forge27-labkit-part3.tex:20`). Ob der einfache Weg das hält, ist neu zu messen; wann, entscheidet der Autor.
4. Betreuung als Anwendungsfall (FORGE-Paper): Die Liste der Abweichungen ist, was ein Betreuer liest; noch nicht beschrieben.
5. Abgleich mit den Quellen des FORGE-Papers zur Vorab-Registrierung (16.12.; gelesen wurden die Library-Notes zu van Miltenburg et al. 2021, Ernst und Baldassarre 2023, Wicherts et al. 2016, nicht die PDFs). Der Weg deckt sich mit ihnen in den Grundzügen; vier Lücken, nicht entschieden:
   1. Die drei Arten von Zusagen des Papers (Kriterium, Qualitätsprüfung, vorab festgelegter Zweig) kommen im neuen Entwurf nur als Kriterium vor. Was aus Qualitätsprüfung und Zweig wird, klärt Schritt 4.
   2. Wicherts et al. verlangen einen Plan, der konkret, eindeutig und abschließend ist, samt Stichprobenplan. Der Weg sagt nicht, wer die Güte des Plans prüft und wie viele Testfälle genügen; nahe liegt eine feste Frage im Audit vor dem Lauf.
   3. Registered Reports lassen den Plan vor den Daten unabhängig begutachten. Im Weg bleibt eine Zahl „bestätigt“, auch wenn das Audit vor dem Lauf fehlte (Abweichung 5). Das entspricht einer Vorab-Registrierung, nicht einem Registered Report.
   4. Das eingereichte Paper beschreibt das heutige labkit (Befunde müssen vor dem Bericht erledigt sein, Start wird verweigert, mechanische Prüfungen sind nicht abwählbar). Der neue Weg weicht davon ab; für eine spätere Fassung des Papers zu beachten.

## Geprüft und nicht geprüft

- Erledigt vorher (15.12.): der Laufzeit-Bau auf dem heutigen labkit (Commits `cd2c9217` bis `a8bc9667`, CHANGELOG Unreleased).
- Geprüft (16.12.): drei Simulationen an synthetischen Fällen mit eingebauten Fehlern; in der zweiten und dritten fand ein unabhängiger Leser alle eingebauten Fehler in beiden Fassungen, nur aus den Symptomen. Zweitmeinungen von Codex zu jeder Entscheidungsrunde, zitierte Stellen stichprobenartig am Code geprüft.
- Nicht geprüft: Kein Mensch hat die Fälle gelesen; synthetische Daten. Ob Menschen einen Lauf in der `steps()`-Form schneller verstehen, ist offen. Ob der Weg die Fälle der heutigen Auswege abdeckt, prüft Schritt 4. labkit ist unverändert; geändert wurden nur Notes und Plan, die schnellen Prüfungen liefen bei jedem Commit, die ganze Testsuite nicht.
