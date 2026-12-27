# Four replays for one decision

## Fixture contract

These invented timetables, questions and labels are public positive and negative controls. They contain no passenger data. The purpose is to test the evaluation pipeline. Neither the questions nor translations have been independently language-reviewed. All results in the starter are exact counts on these fixtures.

Each question has four event rows. Cell 10 means changed search and original reader, while 01 means original search and changed reader. Cell 11 changes both. The repair run replaces the changed search with a third tokenizer while retaining the control cells. The same top two passages are recorded for both readers. Each reader consumes only the first passage. The predictor receives question text, language and corpus. It cannot use the answer key as an input.

The scorer accepts the correct clock string with its gold source. A pending departure requires null for both answer and citation. A wrong source invalidates a correct time. The independent audit checks completeness and unique event keys, passage membership, cited text, reader context, fixture identity, SQL counts and hand-derived outcomes. It does not certify arbitrary external data or independently implement the entire search algorithm.

For counts `y00, y10, y01, y11` in the candidate run, the retrieval change is `9 − 11 = −2` and the reader change is `15 − 11 = +4`. The interaction is `13 − 9 − 15 + 11 = 0`. The total is `13 − 11 = +2`. An aggregate interaction of zero can conceal opposite effects in individual cases.

## Why a better score can still lose

For SW-02 the system should retrieve document `s02` and answer 06:40. Removing the single digit makes its query equally compatible with `s01` and `s02`. The deterministic tie-break selects `s01`, which really does say 06:10. This is a valid citation for the wrong route. Replacing the reader cannot fix the lost route identifier.

The timetable data put all one-digit route collisions in Kiswahili and the marked time corrections in English. The language result detects where the damage occurs in this case set. It does not establish that language causes the damage.

## First confirmation study

**Question** · Does a number-preserving filter improve ranking over retaining every token when query length, language and route format are balanced?

1. Build new paired schedule families crossing language, numeric versus named routes, updated versus unchanged schedules and time-known versus pending cases. Add station names with one-letter identifiers to challenge the repair. Have fluent reviewers check meaning. Keep each family on a single side of every data split.
2. Hold the reader fixed. Compare all-token, length-filtered and number-preserving retrieval. Evaluate source accuracy and downstream task success for each matched family. Hold the corpus and document order fixed for paired runs. Separately randomize document IDs to expose dependence on tie-breaking.
3. Predeclare the family-level effect, margins, minimum sample size, stopping rule and resource ceilings before revealing confirmation results. Simulate plausible discordance using development examples. Report intervals, effect sizes, group sizes and the full set of losses. Reserve new families for confirmation after repairs.
4. Test a separate public retrieval study with MIRACL. Record languages, split, corpus coverage, model revision and relevance policy. Public relevance judgments support ranking analysis. An answer-generation claim needs separate answer labels and independently checked evidence.
5. Prefer the unchanged tokenizer if the more complex approach ties or if the evidence is too weak. Publish a concise negative result if the proposed optimization fails.

## Release boundary

Never reuse the deterministic control verdict as a statistical release result. The master prompt specifies a separate protocol for missing evidence, sufficient power, matched comparisons and confidence bounds. If a live system is non-deterministic, repeat matched trials and report within-family variance. Synthetic, sampled public and full-corpus results belong in separate tables.
