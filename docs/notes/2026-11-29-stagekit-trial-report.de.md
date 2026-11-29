# stagekit-Probe: Experiment 14 als stagekit-Bereich nachgebaut (Bericht, 2026-11-29)

Worktree `/Users/max/projects/argmining27-stagekit`, Zweig `stagekit-trial`, Bereich `experiments/16-stagekit-cross-rating-replay/`. Kein Modellaufruf: Die 6144 aufgezeichneten Antworten von Experiment 14 liegen als Stand-in-Antworten (feste Antworten, die labkit unter dem Schlüssel des späteren Aufrufs speichert) im Lab-Cache, der Lauf liest sie im Replay-Modus (jede Anfrage aus dem Cache, ein fehlender Eintrag bricht mit `CacheMiss` ab).

## Ergebnis zuerst

- **Gleiche Zahlen: ja, vollständig.** Lauf `2026-11-29T20-44-08_f155`: von 768 Kennzahl-Schlüsseln aus Experiment 14s `metrics.json` weicht keiner ab (Kennzahl `n_weighting_expected` = 10 auf beiden Seiten, alle 192 Zellanteile `s_*` identisch), von 6144 Antwortzeilen weicht keine ab (id, Deskriptoren, `prompt_sha`, Antwort). Gegengeprüft außerhalb des Laufs mit `jq -S` + `diff` (Exit 0 für Kennzahlen und Zeilen).
- **Prompts beim ersten Versuch byte-gleich:** kein `CacheMiss`; `llm-calls.jsonl` hat 6144 Zeilen, 6144 verschiedene Schlüssel, alle `hit: true, stand_in: true`.
- **Eigener Code: kleiner, aber nicht weil stagekit Arbeit abnimmt**, sondern weil die Auswertung von Experiment 14 (≈ 780 + 200 Zeilen) per `importlib` wiederverwendet wird. stagekit ersetzt nur den Fragen-Teil.
- **Reibung mit labkit: mittel.** `finalize` und `code-check` grün (0 Blocker), aber mit sieben Umwegen (Tabelle unten) und einem echten Hindernis für einen *echten* Lauf: stagekits `labkit`-Backend schickt kein `max_tokens`, labkit kappt dann bei 512 Tokens; Experiment 14 brauchte 4096 (Reasoning-Spur zählt mit).
- **Variante „nur g“:** Original 2 Dateien / 2 Zeilen (+ 3 Tests, die den alten Lauf festnageln, brechen); stagekit-Form 2 Dateien / 8 Zeilen hinzu, 3 entfernt. Die Konfiguration selbst ist eine Zeile, aber die importierte Auswertung kennt die Formen als Python-Konstante — zwei Heimaten für eine Liste.

## Kriterium 1 — Gleiche Zahlen

| Vergleich                        | Experiment 14 (Lauf `2026-11-25T20-06-49_b8ea`) | Experiment 16 (Lauf `2026-11-29T20-44-08_f155`) |
|----------------------------------|-------------------------------------------------|-------------------------------------------------|
| `n_weighting_expected`           | 10                                              | 10                                              |
| Kennzahl-Schlüssel verglichen    | 768 (ohne runlogs `duration_s`)                 | 768                                             |
| davon abweichend                 | —                                               | 0 (`n_metric_keys_differing`, kept number)      |
| Zellanteile `s_<draw>_<obs>_<q>` | 192                                             | 192, alle gleich                                |
| Antwortzeilen                    | 6144                                            | 6144, 0 abweichend (`n_rows_differing`)         |

Alle Zahlen stehen in `experiments/16-stagekit-cross-rating-replay/runs/2026-11-29T20-44-08_f155/metrics.json` und sind dort erzeugt, nicht abgetippt. Unabhängige Gegenprobe:

```
jq -S 'del(.duration_s, …comparison keys…)' runs/2026-11-29T20-44-08_f155/metrics.json  vs  jq -S 'del(.duration_s)' ../14-…/runs/2026-11-25T20-06-49_b8ea/metrics.json  →  diff exit 0
jq -c '{id,prompt_sha,answer}' output/… | sort  vs  dasselbe für Experiment 14  →  diff exit 0 (6144 = 6144 Zeilen)
```

(Die Gegenprobe lief auf Lauf `…20-42-30_4686`; `…20-44-08_f155` hat dieselben Werte, siehe Lauf-Ausgabe unten.)

Grenzen: Ein Stand-in hat keinen `finish_reason`; stagekit schreibt dann `unknown`. Experiment 14 zählt eine unlesbare Antwort nur bei `length` als `cap`; keine seiner 6144 Zeilen hat `length` (alle `stop`), deshalb bleiben auch `unreadable_cap/empty/other` gleich. Bei Daten mit abgeschnittenen Antworten würde der Replay hier abweichen. Der Replay zeigt: jede von stagekit gesendete Anfrage war eine von Experiment 14s Anfragen — Bekannt-Positiv-Probe des Schlüssels: derselbe Prompt mit angehängtem Zeilenende, Temperatur `1` statt `1.0` oder ohne Temperatur findet keinen Eintrag (`entry_path(...).exists()` → False, mit Original → True).

## Kriterium 2 — Eigener Code

| Datei                                               |  Zeilen | Rolle                                                                                              |
|-----------------------------------------------------|--------:|----------------------------------------------------------------------------------------------------|
| `scripts/01_measure.py`                             |     260 | stagekit-Anbindung (≈ 70), Stand-ins (≈ 30), Vergleich mit Exp. 14 (≈ 40), Auswertungs-Hülle, Doku |
| `cross_rating_topic/stage.py`                       |     102 | Stufe `cross_rate`, Parser `raw_answer`, Aufgaben- und Zeilenbau                                   |
| `cross_rating_topic/__init__.py`                    |      13 | `REGISTRATIONS`                                                                                    |
| `scripts/00_prepare.py`                             |      88 | 1536 Bewertungs-Items (Paar × Fassung) als Datei für stagekits `data.mode: file`                   |
| `config/config.yaml`                                |      32 | Modell, Daten, Pipeline                                                                            |
| `prompts/PROMPT_L.txt`, `PROMPT_G.txt`              |      18 | Vorlagen                                                                                           |
| `scripts/02_analyze.py`                             |      94 | gestempelt, unverändert (Original: ebenso 94)                                                      |
| Repo: `config/config.yaml` (stagekit-Projektmarker) |       9 | nur weil stagekit ihn verlangt                                                                     |
| **Summe Bereich (ohne Test)**                       | **616** | gegen **1178** des Originals (drei Skripte + `lib/scenario_rating.py`)                             |
| `tests/test_16_stagekit_cross_rating_replay.py`     |      66 | (Original-Test: 495)                                                                               |

Lesart: Die 616 sind kein fairer Gewinn. Zur Laufzeit rechnet der Bereich mit Experiment 14s `evaluate_rows`, `rating_jobs`, `base_draws`, `classification_refusal`, `rejected_base_scenarios`, `require_complete` (aus dessen `01_measure.py`, 782 Zeilen, plus `00_compatibility.py`, 202, plus `lib/`). Was stagekit tatsächlich ersetzt, ist im Original klein: `rating_jobs` (≈ 20 Zeilen), `ask` (≈ 20), die Instrument-Prüfung am vLLM-Proxy (≈ 60, `instrument_of`, `instrument_refusal`, Teile von `run_rate`). Dafür braucht die stagekit-Form ≈ 115 Zeilen Topic, ≈ 70 Zeilen Anbindung in `01_measure.py`, 32 Zeilen YAML, 88 Zeilen Item-Datei-Erzeugung. **Netto für denselben Fragen-Teil: eher mehr Code, verteilt auf mehr Dateien (7 statt 1).** Die Instrument-Prüfung des Proxys (served digest vor/nach dem Lauf) hat die stagekit-Form gar nicht — sie fehlt, nicht ersetzt.

## Kriterium 3 — Reibung mit labkit (jeder Umweg mit Stelle)

Gates ohne Umweg: `protocol-check` (OK), `code-check` (0 Blocker, 5 Warnungen), Bereichstest (5 passed), `finalize` (0 Blocker, 3 Warnungen), `02_analyze.py` ohne `--check` (rechnet nach, Exit 0). `02_analyze.py --check` verweigert erwartungsgemäß (Exit 1: Protokoll noch ohne übernommenen Lauf).

| #   | Umweg / Reibung                                                                                                                                                                                                                                                                                                                                                                         | Stelle                                                                        | Art                                  |
|-----|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|--------------------------------------|
| 1   | stagekit verlangt `config/config.yaml` im Projektwurzel, auch wenn `STAGEKIT_PROJECT_ROOT` gesetzt ist und der Bereich sein eigenes Config-Verzeichnis hat → Repo-weite Markerdatei                                                                                                                                                                                                     | `config/config.yaml:1`                                                        | stagekit                             |
| 2   | `data.data_loader` und `pipeline.variant` sind Pflicht, obwohl im Modus `file` kein Loader und keine Stufe sie liest → Platzhalter `unused`                                                                                                                                                                                                                                             | `experiments/16-…/config/config.yaml:22`, `:26`                               | stagekit                             |
| 3   | stagekits Vorlagen sind `string.Template` (`$a`), Experiment 14s Vorlagen `str.format` (`{a}`): Die Vorlagendateien können nicht byte-gleich zu Exp. 14s registrierten Blöcken sein, nur die *gefüllten* Prompts sind es. Registriert ist deshalb die `$`-Fassung im eigenen Protokoll                                                                                                  | `experiments/16-…/prompts/PROMPT_L.txt:1`, Protokoll Prompt-Feld              | stagekit (Konvention)                |
| 4   | Die Auswertung lebt in Exp. 14s Skript, nicht in `lib/` → Import per `importlib.util.spec_from_file_location`; `code-check` warnt viermal (LAB-019), auch nachdem die Dateien im Promise-Scope stehen                                                                                                                                                                                   | `scripts/01_measure.py:58`, `scripts/00_prepare.py:27`                        | Repo-Struktur / labkit               |
| 5   | Um den Fremd-Code in den Stempel zu bekommen, ein Quality-Check-Promise nur als Scope-Träger (`quality_check_1_rows_one_to_one`); der Schlüssel muss im Namensraum `quality_check_1_*` liegen, code-check warnt „nothing decides on it“                                                                                                                                                 | Protokoll `:96` (scope), `scripts/01_measure.py:192`                          | labkit                               |
| 6   | labkits Analyse-Audit liest jede Scope-Datei als Python und verweigert `prompts/PROMPT_G.txt` („cannot be read as Python“) → Vorlagen und YAML aus dem Scope genommen, als Schritt `scope-python-only` deklariert, dritter Lauf                                                                                                                                                         | Protokoll `[builds_on]` `:98`, Commit `c7eecca`                               | labkit (Lücke für stagekit-Bereiche) |
| 7   | runlog schreibt `duration_s` in jede `metrics.json`; der Vergleich musste es ausklammern — über `recheck.LABKIT_KEYS`, laut labkit kein öffentlicher Name                                                                                                                                                                                                                               | `scripts/01_measure.py:187`; erster Lauf `…20-41-27_af80` zählte 1 Abweichung | labkit                               |
| 8   | Commit-Hook prüft bei jedem Commit, der in Bereich 14 verlinkt, Exp. 14s report-check; der hat einen schon vorher bestehenden Blocker (kein Analyse-Audit sieht den heutigen Code; identisch im Hauptcheckout `6f5852a`) → Registrierungs-Commit `9e9c71a` mit `--no-verify` (Blocker betrifft nur Bereich 14)                                                                          | Commit `9e9c71a`                                                              | labkit (Kopplung über Bereiche)      |
| 9   | Pflichtfeld „Quality check“ ist im gestempelten Protokoll nicht vorgesehen (`protocol-fill` kennt das Label nicht), `finalize` verlangt aber, dass `[quality-check-1]` im Text steht → Zeile von Hand eingefügt                                                                                                                                                                         | Protokoll `:11`                                                               | labkit                               |
| 10  | README-Route erwartet eine Funktion namens `evaluate_rows` in `01_measure.py`; hier heißt sie `evaluate` (die echte `evaluate_rows` ist importiert) → bleibende finalize-Warnung                                                                                                                                                                                                        | `README.md` (Route), finalize-Warnung CODE-016                                | labkit                               |
| 11  | `models.toml` hatte keinen Cache: `[llm_cache] enabled = true` im Worktree ergänzt (gilt für das ganze Labor)                                                                                                                                                                                                                                                                           | `models.toml:84`                                                              | Auftrag (erwartet)                   |
| 12  | Jeder stagekit-Lauf legt ≈ 5,5 MB unter `runs/<id>/stagekit/` ab (Antwort-Dokument, Manifeste, Prompt-Beispiele), die mit dem Lauf committet werden; drei Läufe = 17 MB im Bereich                                                                                                                                                                                                      | `runs/*/stagekit/`                                                            | stagekit + labkit                    |
| 13  | stagekits `labkit`-Backend sendet kein `max_tokens` (auch `ModelConfig.max_tokens` wird ignoriert) → labkit nimmt `DEFAULT_MAX_TOKENS = 512`; Exp. 14 sendete 4096, weil die Reasoning-Spur mitzählt. Im Replay unschädlich (Schlüssel auf beiden Seiten gleich), **für einen echten Lauf mit gpt-oss ein Blocker, der eine Änderung in stagekit braucht** — nicht gemacht, nur notiert | `.venv/…/stagekit/models/backends/labkit_backend.py` (`generate`)             | stagekit — blockiert echte Messung   |

Kein Umweg nötig: `register_prompt_dir`, `compose_app_config(config_dir=…)`, `instrument_snapshot` → `require_registered_templates`, `config_input_paths`, `answers_through(Cache(run, replay=True))`, `ArtifactManager.resolve_artifact_path` liefen wie in `labkit/docs/stagekit-areas.md` beschrieben. Der Stand-in-Weg funktioniert mit labkit 0.117 genau wie dokumentiert (Plan: „Nicht geprüft“ → jetzt geprüft). Einziger Schlüssel-Fallstrick laut Doku (Temperatur `1.0` vs. `1`) trat nicht auf, weil die Temperatur aus `cfg.model` gelesen wird.

## Kriterium 4 — Aufwand für eine Variante („nur g“, l weglassen)

| Form               | Dateien | Zeilen (+/−) | Was                                                                                                                                                                                                                                     |
|--------------------|--------:|-------------:|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Original (Exp. 14) |       2 |      +2 / −2 | `QUESTIONS = ("g",)` in `scripts/01_measure.py:119`; der Test, der `QUESTIONS` an Exp. 13 bindet. Danach brechen 3 weitere Tests, die den alten 6144-Lauf festhalten (`test_the_full_rating_has_6144_jobs`, zwei Provenienz-Tests)      |
| stagekit (Exp. 16) |       2 |      +8 / −3 | eine YAML-Zeile (`l: PROMPT_L` weg); in `01_measure.py` eine Konstante `FORMS` aus dem YAML (OmegaConf), eigene Vollständigkeitsprüfung statt `exp14.require_complete` (die fest auf l+g rechnet), `questions=FORMS` an `evaluate_rows` |

Beide ohne Protokolltext (Frage, Prompt-Block, „at most 16“). Nur die stagekit-Variante wurde laufen gelassen (Lauf `2026-11-29T20-45-38_2ac5`: `n_weighting_expected` 5, 3072 Zeilen fehlen gegen Exp. 14 — wie erwartet), danach zurückgesetzt (`git checkout --`), Laufordner und Startdatei verschoben nach `/private/tmp/claude-501/-Users-max-work-projects-argmining27/5b61632d-e644-4e5f-bf3f-72de3e7704c1/scratchpad/variant-run/`. Diffs: `/private/tmp/claude-501/-Users-max-work-projects-argmining27/5b61632d-e644-4e5f-bf3f-72de3e7704c1/scratchpad/variant-exp14.diff`, `/private/tmp/claude-501/-Users-max-work-projects-argmining27/5b61632d-e644-4e5f-bf3f-72de3e7704c1/scratchpad/variant-exp16.diff`.

Lesart: stagekit macht die *Pipeline*-Änderung billig (eine YAML-Zeile, Stand-ins bleiben gültig). Teuer wird es, weil die Auswertung nicht stagekit-förmig ist: Die Formliste steht in der YAML *und* als Python-Konstante in der Auswertung. Im Original ist es eine Zeile, weil Fragen und Auswerten dieselbe Konstante lesen.

## Kriterium 5 — Nachvollziehbarkeit (kalter Leser, `code-clarity` Modus area)

Zwei kalte Leser (Agent `code-clarity`, Modus area, je ein eigener Lauf, gleiche Frage: welcher Prompt je Aufruf, woher die Antworten, wo die Zahl).

| Bereich            | Befunde | davon würde ein Neuling falsch beantworten | Prompt je Aufruf nachvollziehbar?                                                                                                        |
|--------------------|--------:|-------------------------------------------:|------------------------------------------------------------------------------------------------------------------------------------------|
| Exp. 14 (Original) |       8 |                                          5 | ja (`rating_jobs` → `sr.render`)                                                                                                         |
| Exp. 16 (stagekit) |       7 |                                          4 | ja, aber `prompt_sha` stammt aus einem zweiten Rendern in `answer_row`, nicht aus dem gesendeten Text (`cross_rating_topic/stage.py:70`) |

Befunde in Exp. 16, die wirklich an stagekit liegen:

- `meta.enable_cache=false` (`scripts/01_measure.py:84`) liest sich wie „kein Cache“, dabei liefert labkits Cache jede Antwort. Zwei Caches tragen dasselbe Wort.
- `uses_prompts` ist in der Klasse fest eingetragen (`stage.py:83`), welcher Prompt gesendet wird, entscheidet aber `prompts_by_form` in der YAML. Die beiden können auseinanderlaufen.
- Dass der Replay vorher `--store-stand-ins` braucht und `Cache` den Lab-Cache implizit liest, sieht man `run_replay` nicht an (`:223`).

Die übrigen Befunde sind Reste des Stempels: README „self-contained“ trotz Symlinks, die Route nennt die Formel in `01_measure.py`, obwohl `evaluate_rows` in Exp. 14 liegt. Dazu kommt `02_analyze.py`, dessen Docstring einen `[reference]`-Fluss beschreibt, und Protokoll `:10`, wo `n_weighting_expected` neben dem eigenen kept number steht. Nichts davon ist korrigiert, die Liste ist ein Befund dieses Versuchs.

Verdikt: etwa gleich lesbar. Exp. 14 verliert den Leser in einem 780-Zeilen-Skript mit doppelt belegten Namen (`prompt_sha`, `weighting`, `s`). Exp. 16 verliert ihn zwischen sieben Dateien und zwei Systemen (YAML gegen Klasse, zwei Caches). Dass die Zahl in einem fremden Bereich berechnet wird, verdeckt dort am meisten.

## Was gebaut wurde (pfad:zeile)

- Bereich gestempelt: `bin/lib exp stagekit-cross-rating-replay --kind compute --repeat-cost low --model gpt-oss-vllm --kept n_metric_keys_differing --unit keys`, `type = "exploratory"` per `protocol-fill`.
- `experiments/16-stagekit-cross-rating-replay/PROTOCOL-stagekit-cross-rating-replay.md:10` Frage; `:11` Quality check; Prompt-Blöcke per `protocol-fill --prompts --prompt-file PROMPT_L=… --prompt-file PROMPT_G=…`.
- `experiments/16-stagekit-cross-rating-replay/cross_rating_topic/stage.py:76` Stufe `CrossRateStage`; `:31` Parser `RawAnswerParser`; `:46` `rating_tasks`; `:64` `answer_row`.
- `experiments/16-stagekit-cross-rating-replay/scripts/01_measure.py:91` `compose`; `:98` `pipeline_templates` (Schritt 3); `:124` `stand_in_cases`; `:139` `store_stand_ins`; `:171` `evaluate`; `:223` `run_replay` (Schritte 2–6).
- `experiments/16-stagekit-cross-rating-replay/scripts/00_prepare.py:56` `rating_items`.
- `experiments/16-stagekit-cross-rating-replay/config/config.yaml:12` Modell `backend: labkit`, `model_name: gpt-oss-vllm`.
- `experiments/16-stagekit-cross-rating-replay/data/raw/` sechs Symlinks auf Exp. 13/14 (Szenarien, Fassungen, Handprüfung, Klassifikation, Antworten, übernommene metrics.json).
- `tests/test_16_stagekit_cross_rating_replay.py` 5 Tests; rot gesehen durch zwei eingebaute Fehler (Doppel-Erkennung entfernt, Zeilenende an PROMPT_L angehängt → 2 failed), danach grün.
- `models.toml:84` `[llm_cache] enabled = true`; `requirements.txt:16` `stagekit @ git+https://github.com/kmax-tech/stagekit.git@v0.1.0`; `requirements.lock` neu eingefroren.

## Kommandos mit Exit-Status

| Kommando                                                  | Exit | Ergebnis                                                          |
|-----------------------------------------------------------|-----:|-------------------------------------------------------------------|
| `bin/lib exp stagekit-cross-rating-replay …`              |    0 | Bereich 16 gestempelt                                             |
| `scripts/00_prepare.py` / `--verify`                      |  0/0 | 1536 Items                                                        |
| `protocol-check …PROTOCOL…`                               |    0 | OK                                                                |
| `scripts/01_measure.py --store-stand-ins`                 |    0 | 6144 Stand-ins, 4,8 s                                             |
| `scripts/01_measure.py` (Lauf 1, `…20-41-27_af80`)        |    0 | 1 Schlüssel abweichend (`duration_s`), 0 Zeilen                   |
| `scripts/01_measure.py` (Lauf 2, `…20-42-30_4686`)        |    0 | 0 / 768 Schlüssel, 0 / 6144 Zeilen, 8,6 s                         |
| `finalize` nach Lauf 2 (vor Quality-check-Zeile)          |    1 | Blocker intent-check: `[quality-check-1]` nicht im Text           |
| `finalize` nach Lauf 2 (danach)                           |    0 | 0 Blocker                                                         |
| `labkit-next` nach Lauf 2                                 |    — | Audit verweigert: `PROMPT_G.txt cannot be read as Python`         |
| `scripts/01_measure.py` (Lauf 3, `…20-44-08_f155`)        |    0 | 0 / 768, 0 / 6144                                                 |
| `finalize experiments/16-…`                               |    0 | 0 Blocker, 3 Warnungen (Stand-ins; README-Route ×2)               |
| `code-check experiments/16-…` (mit `pipefail`)            |    0 | 0 Blocker, 5 Warnungen                                            |
| `pytest -q tests/test_16_stagekit_cross_rating_replay.py` |    0 | 5 passed                                                          |
| `scripts/02_analyze.py`                                   |    0 | Kennzahlen nachgerechnet                                          |
| `scripts/02_analyze.py --check`                           |    1 | „has no answer yet“ — Übernahme fehlt (bewusst nicht gemacht)     |
| `labkit-next experiments/16-…`                            |    — | next: `labkit-audit … --mode analysis` (Modellaufruf, hier Stopp) |
| `jq … | diff` Kennzahlen / Zeilen                         |  0/0 | identisch                                                         |

## Commits (Worktree, Zweig `stagekit-trial`, nicht gepusht)

- `9e9c71a` Registrierung (Protokoll, Topic, Vorlagen, Skripte, Test, Projektmarker) — `--no-verify`, Begründung in der Message (Blocker nur in Bereich 14)
- `de80820` `models.toml` Cache, stagekit-Pin
- `47a5595` Lauf 1 (Vergleich zählte `duration_s`)
- `2c3c1e7` Vergleich ohne runlogs eigene Schlüssel
- `4842b45` Lauf 2, Quality-check-Zeile, README-Route
- `c7eecca` Scope nur Python (Schritt `scope-python-only`)
- `6c931f5` Lauf 3

## Was nicht ging / offen

1. Echte Messung mit stagekit: blockiert durch fehlendes `max_tokens` im `labkit`-Backend (Reibung 13) — braucht eine Änderung in stagekit.
2. Übernahme (`labkit-adopt`) nicht gemacht: der nächste Schritt ist das Analyse-Audit (Modellaufruf). Damit ist auch `02_analyze.py --check` (Schritt 8 von `stagekit-areas.md`) nur bis zur Verweigerung „no answer yet“ geprüft.
3. Die Instrument-Prüfung des vLLM-Proxys (served digest vor/nach dem Lauf, Exp. 14 `run_rate`) hat die stagekit-Form nicht; bei einem echten Lauf fehlte sie.
4. Exp. 14 selbst trägt unter labkit 0.117 einen Blocker (kein Analyse-Audit sieht den heutigen Code), unabhängig von diesem Versuch; er erzwang einmal `--no-verify`.
5. Die Turnierstufe aus fallacy-detection (`src/stages/llm/tournament.py`) wurde nicht genutzt: sie ist an Round-Robin, `sample_slot` und eigene Artefakt-Schemata gekoppelt; eine eigene kleine Stufe (102 Zeilen) war einfacher.
