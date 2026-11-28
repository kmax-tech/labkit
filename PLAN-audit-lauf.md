# Plan: `labkit-audit` kann den Lauf nennen, den es prüft

**Stand:** 2026-11-28 · Schritt 1 von 8 · wartet auf die nächste Sitzung (Kontext der planenden Sitzung war voll)

**Ziel.** Ein älterer Lauf lässt sich auditieren und danach übernehmen, auch wenn ein neuerer Lauf abgeschlossen ist. Heute prüft `labkit-audit --mode analysis` vor einer Übernahme immer den neuesten abgeschlossenen Lauf; `labkit-adopt AREA RUN_ID` verweigert den älteren, weil sein Audit fehlt, und der genannte Ausweg („audit the answering run as it stands“) trifft wieder den neueren. Nachgestellt am 2026-11-28: [Note](docs/notes/2026-11-28-model-code-alignment.md), „Replayed against the commands“.

**Fertig, wenn:** ein Szenario-Test den Weg zeigt (zwei Messläufe, der ältere mit `--run` auditiert und übernommen, der neuere bleibt die bestehende Warnung), der Zwillingstest ohne `--run` weiter den neuesten Lauf prüft, der Ausweg-Satz der Kette das neue Argument nennt, das Modell die Aktion hat und `docs/model/build.sh` Exit 0 gibt, die ganze Suite Exit 0 hat und ein unabhängiger Leser den Diff gelesen hat.

**Grenzen des Auftrags.** Keine Prüfung wird entfernt oder gelockert. Welche Läufe wählbar sind, bleibt die Regel der Übernahme (abgeschlossen, an dieses Protokoll gebunden, keine Wiederholung). Der zweite Blocker im Zähl-Beispiel (beide Läufe schreiben dieselbe Ausgabedatei) ist nicht Teil davon.

## Schritte

1. → Lesen, bevor etwas entworfen wird: `labkit/gates/audit.py` (Argumente, wo der Lauf gewählt wird), `labkit/formats/answering_run.py` (`bound_answering_run`, `_adopted_choice`), die Stelle, die den Ausweg-Satz baut (`grep -rn "audit the answering run as it stands" labkit`), `docs/architecture.md`, „Public API“ (ein neues, optionales Argument ist eine Ergänzung; prüfen, ob die Liste es führen muss), `docs/coding-style.md` ganz.
2. ○ Entwurf in drei Sätzen in diesen Plan: Name des Arguments (Vorschlag `--run RUN_ID`, nur mit `--mode analysis`), was bei einem nicht wählbaren Lauf gesagt wird, und ob eine bestehende Übernahme Vorrang behält (Vorschlag: ja, mit Übernahme wird `--run` für einen anderen Lauf verweigert, der Weg ist dann der Rückzug).
3. ○ Regeltest zuerst: die Wahl des Laufs als reine Funktion aus Daten im Speicher; dann die Änderung; Zwillingstest ohne Argument.
4. ○ Ausweg-Satz der Kette: nennt `--run <der Lauf>`, wenn der geprüfte Lauf nicht der ist, den das Audit ohne Argument träfe. Alle Leser des Satzes greppen (Tests, Doku, `labkit-next`).
5. ○ Szenario-Test durch die echten Kommandos (Marke `slow`), Vorlage: `tests/test_repair_paths.py` mit `tests/answer_audit.py`.
6. ○ Modell: `AnalysisAudit` über jeden abgeschlossenen Lauf statt nur den Antwortlauf; README-Zeile und Grenze anpassen; `docs/model/build.sh` einmal auf dem Endstand, nichts im Baum anfassen, solange es läuft (etwa eine Stunde, 24 GB freie Platte reichen gerade).
7. ○ Doku: `docs/workflow.md` Schritt 5 und 7, `docs/protocol-run-binding.md` („The answering run“), Kommandoreferenz im `README.md`, `CHANGELOG.md` „Unreleased“; `just overview`, wenn sich eine Fundstelle ändert.
8. ○ Unabhängiges Gegenlesen (`code-clarity`), ganze Suite einmal auf dem Endstand, dann Commits je Schritt.

Danach, klein und getrennt: (a) im Docstring von `report_check.chain_gaps` und in `docs/workflow.md` Schritt 7 sagen, dass die Kette bei der Übernahme früh warnt und der Commit die Zusage trägt; (b) lesen, ob Laufstart (`start_check._committed_registration`) und Kette (`report_check.registration_gaps`) die committete Registrierung über eine gemeinsame Funktion fragen, und wenn nicht, den Befund in die TODO schreiben, nicht nebenbei umbauen.

## Entscheidungen

- `labkit-audit` soll einen Lauf nennen können (Autor, 2026-11-28).
- Keine Codeprüfung wird als „redundant“ entfernt: Das Modell kennt keine verlorenen Aufzeichnungen, keinen Commit an der Prüfung vorbei und keinen Stop-Hook (Autor und Zweitmeinung, 2026-11-28).

## Geprüft und nicht geprüft

- Geprüft: die Lücke selbst, an den echten Kommandos (Beleg-Repo, `2026-11-28-model-alignment-replay/older-run.sh` und `r1.log`).
- Nicht geprüft: alles Weitere; es ist noch nichts gebaut.
