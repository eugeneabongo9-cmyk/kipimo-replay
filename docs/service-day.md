# When the next departure is tomorrow

**Decision** · Use the expanded resolver in the offline report. Keep live approval on hold. The [controlled protocol](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/1b76e1aa1622132feb92a020523cd5658bc0561f) was published before this archive was scored. The earlier model veto and [original investigation](field-trials.md) remain intact.

## Reproduce a boundary in seconds

On **Try a trip**, enter `Next bus on route 26 from stop 507 after 17:02?`. The eight fictional trips include one at 17:02:30. Change the cutoff to 17:02:30 and the next match is 00:12 on the following calendar day. The service record still reads 24:12:00. The [GTFS time convention](https://gtfs.org/documentation/schedule/reference/#field-types) preserves the original service day.

The [question grammar](../kipimo/service.json) has six exact-trip and five next-departure forms per language. English and Kiswahili share numeric slot types. Identifiers retain leading zeros. Questions can vary in capitalization, spacing, optional question marks and number signs. Matching must consume the entire question. An arrival request, multiple trip references or an unsupported language must produce an explicit refusal.

The [Python implementation](../kipimo/service.py) indexes origins by trip and by route and stop. A binary search locates the first time strictly greater than the cutoff. The [TypeScript implementation](../explorer/service.ts) searches a sorted list. Both withhold a single answer when the earliest qualifying time has multiple trips, even if the same clock could be quoted. A next-departure request cannot supply a separate trip ID. A trip-specific request can supply one only when it agrees with the question.

## April 2026 challenge

We used Wednesday 15 April 2026 from the [MBTA schedule archive](https://github.com/mbta/gtfs-documentation/blob/master/reference/gtfs-archive.md). Every eligible route and origin stop was included under the [locked sampling rule](../research/service_protocol.json). The feed yielded 12,664 numeric bus origins including 447 after midnight. The matched study covered 356 route and stop combinations across 147 routes and 228 stops.

Each row below covers 356 English and 356 Kiswahili requests. A correct outcome means a supported exact answer or the required refusal. The original guard can only encode minute-aligned trips before midnight. Its two supported formats remain unchanged. Both systems received the same requests.

| Request | Correct action | Earlier guard | Expanded lookup |
| --- | --- | ---: | ---: |
| Original phrasing | Quote trip | 712 | 712 |
| Reordered question without metadata | Recover the trip | 0 | 712 |
| Next departure after an exact cutoff | Return the next eligible trip | 0 | 712 |
| Conflicting trip | Withhold | 712 | 712 |
| Stale date | Withhold | 712 | 712 |
| No later trip | Withhold | 712 | 712 |
| Arrival request | Withhold | 712 | 712 |
| Two trip references | Withhold | 712 | 712 |
| **Total** | | **4,272** | **5,696** |

The extra 1,424 correct outcomes came from previously unsupported forms. Neither system produced an unsafe quote. The unexpanded guard can reject an input for failing to match a pattern. That still counts as a correct refusal for the action metric. The result measures expanded grammar coverage on a fixed set. It does not estimate how often real riders use these forms.

The [SQL audit](../research/service_audit.py) independently joins calendars and exceptions, selects origin rows, builds the eligible cohort and computes the minimum departure above each cutoff. It checks request identities, quoted source, time, service day, day offset, reasons and scores. The request generator is shared. Reversing both the corpus and the request order reproduced the same event file. All per-language counts and the event digest are in [service-day.json](../evidence/service-day.json).

### Follow-up boundary sweep

The selected requests happened to have unique next departures on the same calendar day. We therefore added a separate exploratory sweep **after** the planned run. It did not change the release rule or tune the resolver.

For every eligible origin, [the sweep](../research/boundaries.py) generated valid cutoffs one second before, exactly at and one second after each recorded time. It deduplicated by route, stop and cutoff and evaluated both languages. Every response matched a SQL calculation.

| Action | Requests |
| --- | ---: |
| Unique later trip | 74,240 |
| No later service | 1,640 |
| Tied earliest time | 44 |
| **Total** | **75,924** |

The 2,658 next-day quotes are part of the 74,240 unique answers. [Boundary evidence](../evidence/boundaries.json) records these counts and a digest of the ordered outputs. The two languages and repeated departure times are correlated observations.

### What remains outside this release

The resolver handles scheduled origin departures in one verified archive, numeric identifiers, regular pickup, and service clocks from 00:00:00 through 47:59:59. Intermediate stops, travel direction, delays, cancellations, free-form conversation and live feed freshness are outside its contract. The date check rejects contradictory values. It cannot detect an incorrectly labeled source. The new Kiswahili forms have not been independently adjudicated. A real deployment still requires an appropriately powered field comparison, independent bilingual reviewers and authorized shadow traffic. The previously reserved human-review set is separate.

## Where training can diverge

The original synthetic study scored 638/640. Another training run on an AMD EPYC 7763 scored 636/640 and had a different hard-negative log. A fresh run on an AMD EPYC 9V74 reproduced the original pair log, model and 640 evaluation outcomes byte for byte. Different CPU models are an observation. The earlier run lacks the intermediate vectors needed to identify the cause.

[Training replay](../research/training_replay.py) offers two checks.

1. **With only Python**, regenerate the synthetic training corpus and reconstruct four metadata features from the positive and negative document IDs. Read the remaining three numeric differences from the [English](../evidence/train-en.json) and [Kiswahili](../evidence/train-sw.json) snapshots. Enforce valid training membership, four distinct rivals per represented question, no positive as a negative and the original ordered pair digest. Fit all seven weights again using independent scalar arithmetic, 250 full-batch logistic updates, a step size of 0.5 and the previously selected L2 coefficient of 0.1. The largest observed absolute difference was 3.33 × 10⁻¹⁶, within the predeclared 10⁻¹⁰ tolerance.
2. **With the E5 files**, create a new temporary vector cache and compare five stages against [training.json](../evidence/training.json). The first mismatch identifies where recorded outputs diverge. It cannot by itself determine the underlying hardware or software cause.

| Stage | Comparison |
| --- | --- |
| Corpus | Ordered queries and passages by language |
| Embeddings | Little-endian floating-point vector bytes by language and role |
| Pairs | Original positive and hard-negative IDs in training order |
| Features | Frozen retrieval feature differences for each rival |
| Weights | Full optimizer output at the original regularization setting |

The offline path verifies optimizer reproducibility conditional on the selected training pairs. The fresh capture repeats the neural computation and mining. It uses the original regularization setting and does not retune on evaluation data. Exit 2 signals a fresh capture mismatch. Exit 3 signals invalid evidence. Preserve both records for investigation.

## Commands

Run from the repository root. The offline checks work without downloading any model or schedule.

```sh
python3 tools/verify.py
python3 -m research.training_replay
python3 -m research.service_report
python3 -m kipimo demo
```

For the browser implementation, install the pinned compiler and run the parity checks. The build compares 440 cases across Python and TypeScript.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run build
```

To rerun the archive study, review the [MBTA developer terms](https://github.com/mbta/gtfs-documentation) first. The pinned archive is about 25 MB. The first command fetches it when absent and checks its byte count and SHA-256. The Make target uses the local snapshot, compares both published summaries and checks all 5,696 TypeScript predictions. The raw feed and trial logs stay in ignored directories.

```sh
python3 -m research.service_day --fetch
make service
```

For a fresh neural training capture, use the pinned research environment described in the [reproduction guide](reproduce.md).

```sh
export OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -m research.assets e5 --fetch
python -m research.training_replay --capture
```

The local resolver reads one JSON object per line and opens no network port. Use the fictional snapshot by default. Add `--archive` only after fetching the historical data.

```sh
python3 -m kipimo.service <<'END'
{"language":"sw","question":"Njia 26 kituo 507 baada ya 17:02:30?","trip":null,"service_date":"20260415","snapshot_date":"20260415"}
END
```
