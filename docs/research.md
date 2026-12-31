# Why build Kipimo Replay?

**Research brief · 27 December 2026**

The distinguishing work is explaining why a proposed AI release should be stopped, finding the smallest useful fix and making that conclusion independently reproducible. A hiring reviewer can challenge the data, change the experiment or rerun the audit.

## Follow-up · 31 December 2026

The [review priority study](priority.md#how-the-literature-informed-the-implementation) connects regression measurement, test prioritization and selective answering. We fixed the queue before joining English references. The strongest original answers tied the more complex margin-drop rule at the primary budget. The [reader study](reader.md) separately checks translation wording, answer equivalence and the cost of changing the baseline.

## Follow-up · 29 December 2026

The [source-removal study](confidence.md) applies research on regressions and selective answering to two failure modes. A stronger overall model can lose individual correct answers, and a model may keep quoting after its source disappears. The report compares a keyword baseline with semantic retrieval, measures retained correct answers, and exposes the assumed share of missing sources. Both public-data experiments remain on hold for release.

## What the market evidence supports

The [Stanford 2026 AI Index, economy chapter](https://hai.stanford.edu/assets/files/ai_index_report_2026_chapter_4_economy.pdf#page=36) reports Lightcast counts for US AI job postings in **2025**. Python appears in 258,674 postings, scalability in 197,744, automation in 190,758, data analysis in 170,396 and SQL in 151,191. A posting may mention several skills. These figures measure demand in that dataset. They do not measure talent scarcity or the chances of getting hired.

[GitHub Octoverse 2026](https://blog.github.com/news-insights/octoverse/octoverse-commits-pushes-reach-new-highs-in-2026-as-developers-build-with-agents/) ranks TypeScript, Python and JavaScript first through third by contributors. The [2026 Stack Overflow language survey](https://survey.stackoverflow.co/2026/technology/data/languages) separately reports extensive use of SQL, Python, shell and TypeScript among respondents. Repository activity, self-reported use and employer demand are different signals. The strongest reason to choose a language is the job it performs here.

### Role signals translated into reviewable work

This is a targeted sample of seven employer descriptions across four companies. It favors relevant specialist roles and cannot represent every AI role. The links may change when hiring closes. The right-hand column gives my proposed project evidence.

| Employer and role | Requirement observed | What a reviewer can inspect |
| --- | --- | --- |
| [OpenAI · Core Experimentation](https://openai.com/careers/data-scientist-core-experimentation-seattle/) | Test statistical methods, examine heterogeneous effects, find logging bias | Paired estimates by family, protocol lock, power simulation and an independently scored replay |
| [Anthropic · Post-Training Model Evaluations](https://job-boards.greenhouse.io/anthropic/jobs/5198255008) | Establish which measures still track model quality during training | Versioned controls, a challenge set, grader disagreement analysis and a reproducible regression |
| [Cohere · Search](https://jobs.ashbyhq.com/cohere/d5cc437c-2397-4c1a-9d12-3a2bf64d98ea) | Improve retrieval datasets, model training, semantic search and serving | BM25 versus dense and fused search, supervised reranking, provenance, latency and per-query errors |
| [Mistral · Eval Platform](https://jobs.ashbyhq.com/mistral.ai/ff382d26-285e-499d-973f-3d789d995ff9/) | Keep evaluations comparable as code, models and benchmarks change | Hashed manifests, a frozen four-cell comparison and a replay command |
| [OpenAI · Codex Core Agent](https://openai.com/careers/applied-ai-engineer-codex-core-agent-san-francisco/) | Measure agent regressions, tool use, cost, latency and reliability | Paired single-pass and bounded agent runs, outcome-based grading, timeout controls and resource curves |
| [OpenAI · Training Performance](https://openai.com/careers/training-performance-engineer-san-francisco/) | Profile utilization, I/O, kernels and distributed execution | A measured hot path, correctness parity, benchmark protocol and a reasoned decision to keep or reject the change |
| [Mistral · Applied AI](https://jobs.ashbyhq.com/mistral.ai/b85acb55-fe6d-4f63-80bb-6309dd26ec58/) | Deliver a usable product across Python, TypeScript and back-end services | A reviewer can inspect a wrong citation, replay a correction and export the evidence |

## Why this project

[LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results) already compares experiments. [Arize Phoenix](https://arize.com/docs/phoenix/evaluation/integrations/overview) already runs evaluations in CI. A dashboard with a list of scores is therefore a weak basis for differentiation. Kipimo focuses on a specific investigation that fits on one screen and can be reproduced without an account.

| Candidate portfolio project | Strongest evidence | Main limitation for this goal |
| --- | --- | --- |
| General document assistant | User experience, retrieval and API integration | Answer quality can be hard to challenge without controlled baselines |
| Standalone GPU optimization | Systems depth and careful measurement | Reviewers may lack suitable hardware. It leaves little room for multilingual NLP and decision science |
| Kipimo Replay | Retrieval, supervised learning, decision science and production checks connected by one failure | Scope can expand too quickly. Keep the CPU demonstration independent of research profiles |

### Why English and Kiswahili

The [MIRACL repository](https://github.com/project-miracl/miracl) and [paper](https://aclanthology.org/2023.tacl-1.63/) provide a credible follow-up for multilingual retrieval. The project lists 799 English and 482 Swahili development queries with relevance judgments. These are separate monolingual retrieval tasks. They are not paired translations or labels for judging generated answers. Report separate results for each language.

The [MEMERAG paper](https://aclanthology.org/2025.acl-long.1101/) motivates checking multilingual grading against native judgments. Independently recruited fluent reviewers would be needed for a strong claim about the QA examples. The starter contains original fictional cases and no MIRACL data.

[Research on confidence intervals in NLP evaluation](https://aclanthology.org/2022.lrec-1.640/) motivates measuring the size and uncertainty of paired differences. The margins, example cases and gates in this prompt are design choices. Estimate reliability and power on development data before using the research policy. No published study validates the exact margins for this project.

## What the prompt actually controls

| Technique | Concrete consequence |
| --- | --- |
| Context engineering and progressive disclosure | Keep persistent instructions brief, then open only the interfaces, tests and evidence needed for the next task |
| Evaluation-driven development | State a falsifiable claim and failing control before editing the implementation |
| Structured output contracts | Require valid keys, versioned trace rows, evidence paths and exact outcomes |
| Few-shot calibration | Give examples that distinguish isolated retrieval damage, joint failure and an inconclusive interval |
| Counterfactual replay and ablation | Cross each component change and hold the other inputs fixed |
| Metamorphic testing and fault injection | Changing input order should preserve results. Removing a matched trial must break verification |
| Independent verification | Recompute scores from original events in SQL, then compare with hand-derived control totals |
| Checkpointing and bounded repair | Save the next command and blocker. Change the hypothesis after repeated failures |
| Tool-use constraints | Cap agent actions, validate arguments and grade the resulting state |
| Separation of development and confirmation | Retire a used holdout before validating a new candidate against fresh evidence |

The underlying guidance includes [Anthropic on context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents), [Anthropic on agent evaluation](https://www.anthropic.com/research/demystifying-evals-for-ai-agents), [OpenAI on long-running coding tasks](https://developers.openai.com/blog/run-long-horizon-tasks-with-codex) and [OpenAI on keeping prompts and repository instructions concise](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra). The two-loop protocol is a project design that combines these ideas. Repetition alone cannot substitute for an independent check.

## Language and delivery policy

Use Python for experimental code, SQL for an independently inspectable audit, TypeScript and its JavaScript output for the evidence interface, and shell or Make for local automation. For systems work, evaluate Rust or C++ against a profiled bottleneck. Use CUDA or Triton only on hardware that can test numerical parity and throughput. Go, R and Java or Kotlin have useful roles when the project actually needs a network worker, an independent statistical implementation or a JVM integration. Each additional language should earn its maintenance cost.

The reusable file follows [GitHub’s prompt-file convention](https://docs.github.com/en/copilot/concepts/prompting-and-context/prompt-files). A repository agent still needs a user invocation and permission to work in that checkout. The starter uses a pinned action and read-only repository access following [GitHub Actions security guidance](https://docs.github.com/en/actions/reference/security/secure-use).

## What to put first on GitHub

Lead with one reproducible failure and the command that demonstrates it. Follow with the four-way table, a minimal repair, the unexplained error and the evidence behind the preferred release. As the real studies finish, add the exact dataset and model revisions, uncertainty intervals, resource costs and failures. Keep synthetic results clearly labeled throughout.
