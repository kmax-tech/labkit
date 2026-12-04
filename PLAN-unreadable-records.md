# Plan: Nicht lesbare Aufzeichnungen — kein Traceback, kein Halt für unbeteiligte Commits

**Stand:** 2026-12-04 · Schritt 2 von 6 · wartet auf den Autor: drei Entscheidungen (unten, 1 bis 3)

**Ziel.** Ein Labor mit Bereichen eines älteren labkit-Stands kann wieder committen, ohne den Hook zu umgehen. Eine Aufzeichnung, die sich nicht lesen lässt, endet immer in einem Befund mit Datei und Ausweg, nie in einem Traceback. Keine Ausgabe behauptet dabei eine Prüfung, die nicht stattfand.

**Fertig, wenn:** die Fälle der Nachstellung als Tests im Repo stehen (je der fehlerhafte Fall und sein korrektes Gegenstück), die ganze Suite Exit 0 hat und die Pin-Anhebung in argmining27 ohne `--no-verify` durchgeht.

## Schritte

1. ✓ Die Funde 13 bis 15 der Probe (`TODO.md`, „stagekit-Bereich unter labkit“) an einem Wegwerf-Labor nachgestellt: vierzehn Fälle, Skript und Ausgaben in `~/projects/labkit-evidence/2026-12-04-unreadable-records-probe/` (`164b052e` dort).
2. → Entscheidungen 1 bis 3 beim Autor.
3. ○ Traceback beheben (kein Vertrag ändert sich): Die Lesefehler einer Laufaufzeichnung werden eine Familie, die fünfzehn Aufrufer von `runs.read_data` fangen sie, und der Einstieg jedes Kommandos fängt, was trotzdem durchkommt.
4. ○ Protokollauswahl des Commit-Hooks wie überall sonst (Entscheidung 3).
5. ○ Reichweite eines Commits bei Aufzeichnungen anderen Formats (Entscheidung 1), mit Hinweiszeile.
6. ○ Unabhängiges Lesen des Diffs, ganze Suite einmal, `CHANGELOG.md`, Funde in `TODO.md` als erledigt vermerken, diesen Plan entfernen.

## Was die Nachstellung zeigt

Ausgangslage ist das Labor, das `docs/examples/count-walkthrough.sh` baut: ein Bereich, ein übernommener Lauf, ein Bericht mit Ergebnisblock. labkit `479b1590` (0.119.0). „Altes Protokoll“ heißt `standard = "0.26"` im Kopf, „alter Lauf“ heißt `schema_version` 4 in `config.json`; beides wurde mit `--no-verify` eingecheckt, als Ersatz für den Stand, den eine ältere labkit-Version hinterlässt.

| Fall                                                                | Kommando                                              | Heute                                                                                               | Urteil                                                      | Beleg              |
|---------------------------------------------------------------------|-------------------------------------------------------|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------|--------------------|
| Unbeteiligter Commit, alles aktuell                                 | `git commit` einer Textdatei                          | geht durch                                                                                          | richtig                                                     | `A0.out`           |
| Unbeteiligter Commit, alter Lauf, aktuelles Protokoll               | `git commit` einer Textdatei                          | gehalten, 3 Blocker                                                                                 | **Fehler** (Fund 13)                                        | `A1.out`           |
| Unbeteiligter Commit, altes Protokoll, aktueller Lauf               | `git commit` einer Textdatei                          | geht durch                                                                                          | richtig; zeigt: nur der Lauf löst den Halt aus              | `A2.out`           |
| Unbeteiligter Commit, altes Protokoll und alter Lauf                | `git commit` einer Textdatei                          | gehalten                                                                                            | **Fehler** (Fund 13, Lage von argmining27)                  | `A3.out`           |
| Ausdrückliche Prüfung des alten Bereichs                            | `report-check`, `finalize`, `labkit-next` mit Bereich | Ablehnung mit Exit 2 und dem Satz „reproduced with the labkit release it was written for“           | richtig: keine Prüfung behauptet                            | `A3.out`           |
| Bericht zeigt eine Zahl aus altem Lauf                              | `git commit` des Berichts                             | Blocker „cannot be rendered“, danach Traceback                                                      | Blocker richtig, **Traceback Fehler**                       | `A3.out`, `A4.out` |
| Bericht zeigt eine Zahl, deren aktuelle Aufzeichnung beschädigt ist | `git commit` des Berichts                             | Traceback an derselben Stelle                                                                       | **Fehler**, und nicht auf alte Formate beschränkt           | `C3.out`           |
| Commit ändert eine Eingabe eines aktuellen Bereichs                 | `git commit` der Eingabedatei                         | gehalten: „is not the bytes the run read“ mit beiden Prüfsummen                                     | richtig                                                     | `B0.out`           |
| Commit ändert eine Eingabe des alten Bereichs                       | `git commit` der Eingabedatei                         | gehalten, aber mit demselben Text wie beim unbeteiligten Commit; die geänderte Eingabe nennt nichts | gehalten aus dem falschen Grund                             | `B3.out`           |
| Aktuelle Aufzeichnung beschädigt, unbeteiligter Commit              | `git commit` einer Textdatei                          | gehalten, mit Dateipfad und Ausweg, kein Traceback                                                  | richtig                                                     | `C1.out`, `C2.out` |
| Commit ändert das Schemafeld einer aktuellen Aufzeichnung           | `git commit` von `config.json`                        | gehalten: „the closed run's config.json (changed) in the index since HEAD“                          | richtig; der Befund braucht die Aufzeichnung nicht zu lesen | `D1.out`           |
| Commit ändert das Standardfeld eines aktuellen Protokolls           | `git commit` des Protokolls                           | gehalten: Pflichtprüfung des Kopfs                                                                  | richtig                                                     | `D2.out`           |
| Vollständige Protokollkopie unter `data/`                           | `git commit` der Kopie                                | gehalten: „DUPLICATE protocol id“                                                                   | **Fehler** (Fund 15, schärfer als notiert)                  | `E0.out`           |
| Unvollständige Protokollkopie unter `data/`                         | `git commit` der Kopie                                | gehalten: Pflichtfeld fehlt                                                                         | **Fehler** (Fund 15)                                        | `E1.out`           |

In argmining27 (`c902101`) tragen die Bereiche 06 und 07 beides, altes Protokoll (`0.26`) und alten Lauf (Schema 4). Die Bereiche 01 bis 05 tragen ein altes Protokoll ohne übernommenen Lauf und halten keinen Commit.

## Drei getrennte Ursachen

**Traceback.** `runs.read_data` verspricht im Docstring `None` für eine nicht lesbare Aufzeichnung und nennt als Fehler nur `ArtefactError`. Tatsächlich wirft es bei einer nicht lesbaren `config.json` `RunConfigError`. Von sechzehn Aufrufern mit `try` fangen fünfzehn nur `ArtefactError`; allein `labkit/gates/report_hold.py:773` fängt beide. Nachgestellt ist der Traceback an `labkit/gates/report_hold.py:670`. Die Stelle aus Fund 14, `labkit/checks/report_review_inputs.py:252`, hat dasselbe Muster, ist aber nicht nachgestellt. Die Ursache ist kein altes Format: Eine beschädigte aktuelle Aufzeichnung löst denselben Traceback aus. `files.ReadError` ist schon die gemeinsame Klasse für `ArtefactError` und `SourceError`; `RunConfigError` gehört nicht dazu.

**Halt des unbeteiligten Commits.** `scope_sha.reached_from_outside` (`labkit/formats/scope_sha.py:460`) gibt „erreicht“ zurück, sobald `adopted_inputs` die Aufzeichnung nicht lesen kann, gleich aus welchem Grund. Den Grund trägt der Fehler schon als Datum (`RunConfigError.cause`, Wert `OTHER_SCHEMA` gegenüber fehlend, verweigert, beschädigt). Die Stelle fragt ihn nicht ab.

**Protokollkopie unter `data/`.** `agent_hooks.commit_gates` (`labkit/gates/agent_hooks.py:476`) wählt Protokolle nach dem Dateinamen. `repo.repo_protocols` und `repo.indexed_files` lassen `data/` und `runs/` aus (`repo.SKIP_DIRS`). Mit den anderen beiden Ursachen hat das nichts zu tun.

Die Vermutung einer gemeinsamen Ursache aus dem ersten Vorschlag hält damit nicht. Auch die Regel „ein Bereich anderen Formats wird von keinem Gate gelesen“ ist nicht nötig: Die ausdrückliche Prüfung lehnt heute schon richtig ab, und der Bericht mit alter Zahl wird heute schon gehalten.

## Vorgeschlagene Korrekturen, je die kleinste

**Traceback (Schritt 3).** `RunConfigError` wird ein `ReadError`, seine Ursachen bleiben. Die fünfzehn Aufrufer fangen `ReadError`; an jeder Stelle wird geprüft, ob ihr bisheriger Weg für `ArtefactError` („eine andere Prüfung nennt es“) auch für die nicht lesbare Aufzeichnung stimmt. `console.exit_with` fängt zusätzlich jeden `ReadError`, der einem Kommando entkommt, und lehnt mit seinem Satz und Exit 2 ab. Exit 2 heißt „konnte nicht laufen“ und ist nie ein bestandener Check. Andere Ausnahmen fängt der Einstieg weiter nicht, ein Programmierfehler bleibt ein Traceback. `read_data` bekommt den Docstring, der sein Verhalten beschreibt.

**Reichweite (Schritt 5).** In `reached_from_outside` gilt eine Aufzeichnung anderen Formats (`OTHER_SCHEMA`) als „von außen nicht erreicht“. Fehlend, verweigert und beschädigt bleiben „erreicht“, wie heute. Der Hook nennt die so ausgelassenen Bereiche in einer Zeile mit Lauf und Schemaversion. Ein Pfad im Bereich selbst erreicht ihn weiter über den eigenen Pfad; darüber hält der Hook heute das geänderte Schemafeld, und ein Test muss zeigen, dass das so bleibt.

**Protokollauswahl (Schritt 4).** Der Hook nimmt die Auswahl von `repo.repo_protocols` in ihrer Fassung für den Index.

## Entscheidungen

Offen, beim Autor:

1. **Reichweite eines Commits bei altem Lauf (Vertragsänderung).** Ja heißt: Ein Commit außerhalb eines Bereichs hält nicht mehr an, wenn dessen übernommener Lauf ein anderes Schema trägt; der Hook nennt den Bereich in einer Hinweiszeile. Preis: Ändert der Commit eine Eingabe dieses Bereichs, merkt labkit es nicht, denn die Eingabeliste steht in der Aufzeichnung, die es nicht liest. Dafür spricht der bestehende Vertrag: Ein solcher Bereich wird an seinem eigenen Commit mit seiner eigenen labkit-Version reproduziert, und dort liegt die alte Eingabe. Empfehlung: ja.
2. **Bericht, der eine Zahl aus einem alten Lauf zeigt.** Heute hält jeder Commit dieses Berichts an („cannot be rendered“). Bleibt das so, kann ein Labor einen solchen Bericht unter der neuen Version nicht mehr ändern, bis die Zahl neu gemessen oder der Block entfernt ist. Die Alternative ist ein eigener Zustand „Zahl aus labkit X, hier nicht geprüft“, der warnt statt hält; das ist ein neuer Befund und ein neuer Vertrag. Empfehlung: jetzt so lassen und nur den Traceback beheben; erst entscheiden, wenn ein Labor an diesem Halt hängt.
3. **Protokollkopien unter `data/` und `runs/`.** Ja heißt: Der Hook prüft sie nicht mehr, weder Pflichtfelder noch doppelte Kennung, wie alle anderen Kommandos. Empfehlung: ja.

Entschieden:

- Kein umfassender Umbau vor der Nachstellung; die drei Fragen „welche Bereiche trifft ein Commit“, „prüfe diesen Bereich“ und „bestätige diese Zahl“ werden getrennt behandelt (Autor, 2026-12-04, nach einer Zweitmeinung).

## Geprüft und nicht geprüft

- Geprüft: die vierzehn Fälle der Tabelle, je ein Lauf, mit `cases.sh` aus dem Beleg-Verzeichnis; Exit-Status und Ausgabe stehen in den `.out`-Dateien. Die Kontrollfälle (alles aktuell, geänderte Eingabe eines aktuellen Bereichs) verhalten sich wie erwartet.
- Geprüft: Standard und Schema je Bereich in argmining27, aus Protokollkopf und `config.json` gelesen.
- Nicht geprüft: der Traceback an `report_review_inputs.sources_text` (Fund 14 nennt diese Stelle; nachgestellt ist eine andere mit demselben Muster).
- Nicht geprüft: die vorgeschlagenen Korrekturen; gebaut ist nichts.
- Nicht geprüft: Stop-Hook und `preflight` an den Fällen; die Nachstellung lief über den Commit-Hook und die ausdrücklichen Kommandos.
- Nebenfund, nicht Teil dieses Plans: `labkit-check` endet im Wegwerf-Labor mit einem Traceback (`ValueError`, die `labkit`-Zeile in `requirements.lock` ist ein editierbarer Pin). Steht in `TODO.md`.
