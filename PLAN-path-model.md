# Plan: labkit beschreibt einen richtigen Weg, zeichnet Abweichungen auf und verlangt an der Grenze zum Paper nur ihre Begründung

**Stand:** 2026-12-15 · Schritt 1 von 6 · wartet auf eine neue Sitzung: die Note zum Weg schreiben, Ausgangspunkt ist der Entwurf unten

**Ziel.** Heute verbietet labkit viele einzelne Abkürzungen und hat für jeden Sonderfall einen eigenen Ausweg (reparieren, übergeben, diskutieren, zurückziehen, ersetzen, Audit-Entscheidungen); bei 82 000 Zeilen Code und 5 061 Tests ist das für einen Menschen eine Blackbox, und ein Agent findet immer neue Wege daran vorbei. Danach beschreibt labkit einen Weg — erkunden, Plan festlegen, auf unberührten Daten testen, berichten —, zeichnet während der Arbeit auf, ohne aufzuhalten, gleicht an der Grenze zum Paper die Geschichte gegen den Weg ab und listet jede Abweichung. Der einzige Ausweg: die Abweichung begründen, der Bericht nennt sie. Idee des Autors vom 29.11. („Erlaubnisliste statt Umgehungsliste“, `TODO.md`), zusammengeführt mit „Erkunden als Note“ ([Entwurf](docs/notes/2026-12-15-exploration-as-note.md)).

**Fertig, wenn:** der Weg auf einer Seite erklärt ist; ein kleines TLA-Modell zeigt, dass kein Bericht eine unbegründete Abweichung durchlässt; jede heutige Regel und Prüfstelle ist eingeordnet (deckt der Weg sie, braucht sie einen eigenen Grund, fällt sie weg); der Autor hat entschieden, ob labkit in sich verschlankt oder ein neuer Kern entsteht.

## Schritte

1. → Den Weg in Alltagsworten aufschreiben: Stationen, was jede aufzeichnet, was als Abweichung zählt, wie sie begründet wird. Note unter `docs/notes/`, höchstens eine Seite Kern.
2. ○ Bestand der heutigen Auswege und Stationen aus `docs/gate-stations.md` und `docs/rules-map.md` (erzeugt, nichts neu zu zählen): welcher Ausweg behandelt welchen Fall.
3. ○ Kleines TLA-Modell des Wegs neben `docs/model/AreaLifecycle.tla`: Übergänge des Wegs, eine Fehleraktion „Schritt außerhalb des Wegs“, Eigenschaft „kein Bericht mit unbegründeter Abweichung“. Zustandszahl und Laufzeit festhalten.
4. ○ Bestandsaufnahme gegen den Weg: je Regel des Standards und je Prüfstelle eine Zeile — vom Weg gedeckt / eigener Grund nötig (welcher) / entfällt; wo vorhanden, ob sie in einem echten Labor je angeschlagen hat. Tabelle in der Note.
5. ○ Skizze des Nachspielens: welche Aufzeichnungen die Geschichte bilden, wie ein Schritt einem Übergang zugeordnet wird, grobe Größe des Codes.
6. ○ Entscheidung des Autors: in labkit verschlanken oder neuer Kern (alte Labore behalten ihren Pin).

## Entwurf aus der Sitzung vom 15.12. (Ausgangspunkt für Schritt 1)

Der Weg, wie er im Gespräch stand, mit den Entscheidungen unten eingearbeitet:

| Station                                | Was man tut                                                                                                                                  | Was labkit aufzeichnet                                   | Was blockiert                        |
|----------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------|--------------------------------------|
| 1. Erkunden                            | Arbeitsnotiz (fünf Zeilen), Frage, Daten und Begriff frei ändern                                                                             | jeden Lauf: Commit, Parameter, Eingaben, Ausgaben        | nichts; labkit erinnert an die Notiz |
| 2. Plan festlegen und Umsetzung prüfen | Hypothese, Auswertung, Ausschlüsse, zurückgelegte Rohtexte benennen; Sollwerte von Hand, Randfälle, ein kleiner Durchlauf, ein zweiter Leser | den eingefrorenen Plan und den benannten geprüften Stand | nichts                               |
| 3. Testen                              | einmal auf den zurückgelegten, nach der endgültigen Richtlinie annotierten Texten                                                            | den Lauf und ob er zu Plan und geprüftem Stand passt     | nichts                               |
| 4. Berichten                           | Zahl ins Paper, mit Status erkundend oder bestätigt                                                                                          | —                                                        | eine Abweichung ohne Begründung      |

Vermutete Arten von Abweichung (ob sie den Großteil der heutigen Prüfungen decken, zeigt erst Schritt 4): die Zahl lässt sich aus keinem aufgezeichneten Lauf nachrechnen; der Testlauf passt nicht zum Plan oder geprüften Stand; die Testdaten wurden vor dem Festlegen angeschaut; mehrere Testläufe, der Bericht nimmt einen; eine Aufzeichnung fehlt, ist kaputt oder widerspricht einer anderen.

Offen, vor Schritt 1 mit dem Autor zu klären:

1. Ist „Erkunden → Berichten“ ohne Station 2 und 3 ein erlaubter kürzerer Weg (der Zeitdruck-Fall), dessen Ergebnis „erkundend“ heißt?
2. Sind die Audits (Modellprüfungen vor und nach dem Lauf) eine Station oder ein Werkzeug, das man in Station 2 benutzt?
3. Blockiert labkit irgendwo außer an der Grenze zum Bericht? Vorschlag der Sitzung: nirgends.

Hintergrund in Dateien: Erkunden als Note und die drei Stationen ([Entwurf](docs/notes/2026-12-15-exploration-as-note.md)); die Zweitmeinungen von Codex zu diesem Plan liegen nicht im Repo, ihre Einwände stehen unter „Entscheidungen“.

## Entscheidungen

- Autor, 2026-12-15: erst den richtigen Weg aufschreiben, dann die Bestandsaufnahme gegen ihn.
- Autor, 2026-12-15: ein Ausweg statt vieler — Abweichung begründen, der Bericht nennt sie. Großer Formatbruch; alte Labore behalten ihren Pin.
- Autor, 2026-12-15, nach Gegenlesen durch Codex: Erkunden beginnt mit einer Arbeitsnotiz als Mini-Protokoll (Frage oder Vermutung; Daten und Fälle; vorläufige Definition und Messgröße; was dafür, dagegen oder unentschieden spräche; nächster Versuch). labkit erinnert, verweigert nicht; Ergänzungen datiert, nachträglich Rekonstruiertes als solches erkennbar. Die Notiz bekommt keine Pflichtfelder dazu; das Protokoll entsteht erst in Station 2 und verweist auf Notiz und Läufe.
- Autor, 2026-12-15: die Prüfung der Umsetzung gebündelt am Ende von Station 2, vor dem Öffnen der zurückgelegten Daten. Codex' Einwand eingearbeitet: Sie erzeugt einen benannten geprüften Stand; eine spätere Änderung entwertet die betroffenen Teile, die erneut geprüft werden. Außerhalb bleiben, ohne einen Lauf aufzuhalten: die Aufzeichnung jedes Laufs, die Prüfung des abgeschlossenen Laufs (Herkunft, Ausgaben) und die Prüfung der Aussagen im Bericht.
- Autor neigt zu ja, 2026-12-15: zwei Arten von Begründung statt des heutigen Reparaturwegs — „Fehler im Code“ (Bestätigung kann stehen) und „Entscheidung nach dem Ergebnis“ (frische Daten oder erkundend). Codex' Einwand: Der Ändernde schlägt die Art nur vor; ein unabhängiger Leser entscheidet anhand von Plan, Diff und beiden Ausgaben, und bis dahin heißt der Stand „ungeklärt“. Reine Textkorrekturen brauchen keine neue Messung.
- Erledigt 15.12.: der Laufzeit-Bau lief vorher, auf dem heutigen labkit (Commits `cd2c9217` bis `a8bc9667`, CHANGELOG Unreleased).
- Grenze, bekannt: TLA prüft den Entwurf, nicht den Code; das Nachspielen der Geschichte ist das Bauteil, das den Weg im Code durchsetzt.

## Geprüft und nicht geprüft

- Geprüft: noch nichts.
- Nicht geprüft: ob der Weg die Fälle der heutigen Auswege wirklich abdeckt — das ist Schritt 4.
