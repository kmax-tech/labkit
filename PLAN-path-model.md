# Plan: labkit beschreibt einen richtigen Weg, zeichnet Abweichungen auf und verlangt an der Grenze zum Paper nur ihre Begründung

**Stand:** 2026-12-15 · Schritte 1 und 2 als Entwurf geschrieben, der Autor liest beide; beide Fragen daraus am 15.12. entschieden (Übernahme wird eine Zeile im Plan; Lauf ohne Audit vor dem Lauf begründbar)

**Ziel.** Heute verbietet labkit viele einzelne Abkürzungen und hat für jeden Sonderfall einen eigenen Ausweg (reparieren, übergeben, diskutieren, zurückziehen, ersetzen, Audit-Entscheidungen); bei 82 000 Zeilen Code und 5 061 Tests ist das für einen Menschen eine Blackbox, und ein Agent findet immer neue Wege daran vorbei. Danach beschreibt labkit einen Weg — erkunden, Plan festlegen, auf unberührten Daten testen, berichten —, zeichnet während der Arbeit auf, ohne aufzuhalten, gleicht an der Grenze zum Paper die Geschichte gegen den Weg ab und listet jede Abweichung. Der einzige Ausweg: die Abweichung begründen, der Bericht nennt sie. Idee des Autors vom 29.11. („Erlaubnisliste statt Umgehungsliste“, `TODO.md`), zusammengeführt mit „Erkunden als Note“ ([Entwurf](docs/notes/2026-12-15-exploration-as-note.md)).

**Fertig, wenn:** der Weg auf einer Seite erklärt ist; ein kleines TLA-Modell zeigt, dass kein Bericht eine unbegründete Abweichung durchlässt; jede heutige Regel und Prüfstelle ist eingeordnet (deckt der Weg sie, braucht sie einen eigenen Grund, fällt sie weg); der Autor hat entschieden, ob labkit in sich verschlankt oder ein neuer Kern entsteht.

## Schritte

1. → Den Weg in Alltagsworten aufschreiben: Stationen, was jede aufzeichnet, was als Abweichung zählt, wie sie begründet wird. Note unter `docs/notes/`, höchstens eine Seite Kern. Entwurf: `docs/notes/2026-12-15-the-path.md`, wartet auf die Lesung des Autors.
2. → Bestand der heutigen Auswege und Stationen aus `docs/gate-stations.md` und `docs/rules-map.md` (erzeugt, nichts neu zu zählen): welcher Ausweg behandelt welchen Fall. Entwurf: `docs/notes/2026-12-15-ways-out-inventory.md` — 21 Auswege; erste Lesung: 9 werden zur Begründung, 4 zur Textkorrektur oder anderer Laufangabe, 5 ohne Fall, 3 bleiben (einer vereinfacht). Wartet auf die Lesung des Autors.
3. ○ Kleines TLA-Modell des Wegs neben `docs/model/AreaLifecycle.tla`: Übergänge des Wegs, eine Fehleraktion „Schritt außerhalb des Wegs“, Eigenschaft „kein Bericht mit unbegründeter Abweichung“. Zustandszahl und Laufzeit festhalten.
4. ○ Bestandsaufnahme gegen den Weg: je Regel des Standards und je Prüfstelle eine Zeile — vom Weg gedeckt / eigener Grund nötig (welcher) / entfällt; wo vorhanden, ob sie in einem echten Labor je angeschlagen hat. Tabelle in der Note. Beleg aus einem echten Labor: was die Agenten in argmining27-paper aufgehalten hat (acht Klassen aus 20 Sitzungen, internes Beleg-Repo `2026-12-15-argmining27-agent-trouble/`, Kurzfassung in `TODO.md`, „Beim Aufsetzen eines Labors“).
5. ○ Skizze des Nachspielens: welche Aufzeichnungen die Geschichte bilden, wie ein Schritt einem Übergang zugeordnet wird, grobe Größe des Codes.
6. ○ Entscheidung des Autors: in labkit verschlanken oder neuer Kern (alte Labore behalten ihren Pin).

## Der Weg

Steht in der Note [Der Weg](docs/notes/2026-12-15-the-path.md): zwei Wege, die vier Stationen, die Voraussetzung, sieben Arten von Abweichung, die Begründung. Hintergrund: [Erkunden als Note](docs/notes/2026-12-15-exploration-as-note.md); die Zweitmeinungen von Codex liegen nicht im Repo, ihre Einwände stehen unter „Entscheidungen“.

## Entscheidungen

- Autor, 2026-12-15: erst den richtigen Weg aufschreiben, dann die Bestandsaufnahme gegen ihn.
- Autor, 2026-12-15: ein Ausweg statt vieler — Abweichung begründen, der Bericht nennt sie. Großer Formatbruch; alte Labore behalten ihren Pin.
- Autor, 2026-12-15, nach Gegenlesen durch Codex: Erkunden beginnt mit einer Arbeitsnotiz als Mini-Protokoll (Frage oder Vermutung; Daten und Fälle; vorläufige Definition und Messgröße; was dafür, dagegen oder unentschieden spräche; nächster Versuch). labkit erinnert, verweigert nicht; Ergänzungen datiert, nachträglich Rekonstruiertes als solches erkennbar. Die Notiz bekommt keine Pflichtfelder dazu; das Protokoll entsteht erst in Station 2 und verweist auf Notiz und Läufe.
- Autor, 2026-12-15: die Prüfung der Umsetzung gebündelt am Ende von Station 2, vor dem Öffnen der zurückgelegten Daten. Codex' Einwand eingearbeitet: Sie erzeugt einen benannten geprüften Stand; eine spätere Änderung entwertet die betroffenen Teile, die erneut geprüft werden. Außerhalb bleiben, ohne einen Lauf aufzuhalten: die Aufzeichnung jedes Laufs, die Prüfung des abgeschlossenen Laufs (Herkunft, Ausgaben) und die Prüfung der Aussagen im Bericht.
- Autor neigt zu ja, 2026-12-15: zwei Arten von Begründung statt des heutigen Reparaturwegs — „Fehler im Code“ (Bestätigung kann stehen) und „Entscheidung nach dem Ergebnis“ (frische Daten oder erkundend). Codex' Einwand: Der Ändernde schlägt die Art nur vor; ein unabhängiger Leser entscheidet anhand von Plan, Diff und beiden Ausgaben, und bis dahin heißt der Stand „ungeklärt“. Reine Textkorrekturen brauchen keine neue Messung.
- Autor, 2026-12-15, nach Zweitmeinung von Codex: „Erkunden → Berichten“ ist ein erlaubter kürzerer Weg, keine Abweichung; seine Zahl heißt „erkundend“.
- Autor, 2026-12-15: das Audit vor dem Lauf ist ein Werkzeug in Station 2, sein Ergebnis Teil des geprüften Stands; fehlt es, ist der geprüfte Stand unvollständig (Abweichung „geprüfter Stand fehlt, ist unvollständig oder passt nicht“). Das Audit der Auswertung steht an der Grenze zum Bericht und gilt für beide Wege.
- Autor, 2026-12-15: labkit sperrt nur an der Grenze zum Bericht; vorher warnt es, sobald etwas geschieht (etwa beim Lesen zurückgelegter Texte), damit man umsteuern kann.
- Autor, 2026-12-15: „der Text sagt nicht mehr, als die Zahl trägt“ hat zwei Teile — die Auswahl offenlegen (Status, Zahl der Varianten, nach Ergebnis gewählt; labkit vergleicht exakt mit den Aufzeichnungen) und das Audit der Auswertung mit drei festen Fragen (nur statischer Beleg).
- Autor, 2026-12-15: Nachrechenbarkeit ist keine Ausnahme vom Begründen, sondern Voraussetzung: eine Zahl ohne nachrechenbaren Lauf steht nicht auf dem Weg, keine Begründung gibt sie frei. „Aufzeichnung fehlt“ teilt sich damit: die des berichteten Laufs fällt unter die Voraussetzung, jede andere ist eine begründbare Abweichung.
- Autor, 2026-12-15: ein Audit der Auswertung, das nicht lief, ist eine begründbare Abweichung und sperrt nicht — sonst wartet die Arbeit auf das Audit, und ein Audit, das nicht fertig wird oder dessen Befunde sich nicht klären lassen, hält den Bericht ohne Ausweg fest. Das ersetzt für diesen Fall die heutige Regel, dass eine Prüfung, die nicht laufen konnte, sperrt.
- Autor, 2026-12-15: bei mehreren Varianten gilt die Wahl als nach dem Ergebnis getroffen; labkit prüft exakt nur die Anzahl, ein anderer Grund wird begründet. Eine Textkorrektur ist eine Änderung, die nichts ändert, was ein Lauf liest; sie braucht weder Messung noch Begründung, auch am Wortlaut des Plans („so einfach wie möglich, ich ändere das oft“).
- Autor, 2026-12-15, nach Zweitmeinung von Codex („einfach und möglichst nachvollziehbar“): (1) ein Lauf ohne Audit vor dem Lauf ist begründbar (Abweichung 5), keine Startsperre, labkit warnt vor dem Start; Befunde eines gelaufenen Audits bleiben eigene Abweichungen, die Begründung des fehlenden Audits deckt sie nicht. Ersetzt für diesen Fall LAB-017. (2) Das Audit der Auswertung bekommt eine vierte Frage: Berechnet der Code, was Plan und Bericht sagen? (3) Die Übernahme als Freigabeprozess entfällt: auf dem bestätigten Weg nennt der Plan nach dem Testlauf in einer Zeile den antwortenden Lauf, den alle Berichte und die Nachrechnung lesen; auf dem kurzen Weg nennt ihn der Bericht. Zurückziehen, Übergabe, Diskussionsblock und die Reviews der Übernahme fallen weg.
- Erledigt 15.12.: der Laufzeit-Bau lief vorher, auf dem heutigen labkit (Commits `cd2c9217` bis `a8bc9667`, CHANGELOG Unreleased).
- Grenze, bekannt: TLA prüft den Entwurf, nicht den Code; das Nachspielen der Geschichte ist das Bauteil, das den Weg im Code durchsetzt.

## Geprüft und nicht geprüft

- Geprüft: noch nichts.
- Nicht geprüft: ob der Weg die Fälle der heutigen Auswege wirklich abdeckt — das ist Schritt 4.
