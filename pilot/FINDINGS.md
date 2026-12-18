# Feasibility findings · 18 December 2026

**Release disappearance alone gives no cases for the principal evaluation.**
The strongest next experiment is to review dated changes in indication scope
on assertions retained across both releases, with release differencing as a
baseline. These screens establish candidate availability. No graph assertion
has yet received an independent reference judgement.

[Reproduction guide](EXTENDED.md) · [Counts by pilot](metrics.json) · [Sources](sources.json)

## What entered the review queue?

| Screen | Distinct graph endpoint pairs |
|---|---:|
| Original manually shortlisted regulatory candidates | 17 |
| Earlier regulatory events with a literal condition mention | 45 |
| Condition mentioned in a label with changed word sequence | 19 |
| MONDO cross-reference change | 188 |
| Union after deduplication | 260 |

Nine edges have multiple signals. **74** have at least one regulatory or label
signal. **186** have only an ontology signal. Count a graph edge once by its two
endpoint IDs. A condition may appear elsewhere in an edited section. Review the
actual changed passage. The graph can omit age, formulation, line of therapy or
jurisdiction, in which case a qualified label change may leave the broad edge true.
A single event can affect multiple edges.

## Source and terminology checks

- **01.** Of 12,047 and 12,231 indication rows, 2,513 and 2,521 lacked usable
  exact keys. Deduplication left 9,505 and 9,678 drug structure / SNOMED pairs
  on 1 November 2023 and 25 September 2026. All 9,505 persisted. Of these,
  4,346 matched once, 42 multiple times and 5,117 had no exact match against
  4,420 DrugCentral-tagged OptimusKG indications. Two edges lacked comparable IDs.
  Catalogue release dates do not establish the underlying graph build date.
- **05.** The 173 new source pairs cover 143 structures. None matched an exact
  DrugCentral indication edge. 35 involve drugs already present among the earlier
  comparable indications, including 24 with both endpoints already represented.
  In 50 cases the earliest exact ingredient match to an original Drugs@FDA
  application approval falls in the interval, 29 predate it and 94 lack matches.
  This check cannot date the specific indication. Missing edges measure coverage.
- **07.** Of 758 graph-linked SNOMED codes, 601 retained the same active MONDO
  xref set, 134 were absent in both, 20 changed, two gained mappings and one
  lost mappings. Two previously linked MONDO terms became obsolete. The 23
  differences concern 185 source pairs and 188 graph edges. The screen compares
  explicit SCTID xrefs on active terms, without inferring equivalence or splits.
- **08.** Ten files gave eight distinct extracted relationship tables. Both
  2020 exports matched each other, as did the two 2026 exports. From 2018 to
  2026, comparable indications grew from 8,455 to 9,678 with 1,227 gains and
  four losses. Each loss coincided with a new code for the same drug. Two kept
  the association ID. No lost pair matched the pinned graph exactly. Check
  scope and code history before interpreting substitutions.
- **09.** No observed loss switched to contraindication on the same key.
  Among 70,380 graph drug–disease edges, 339 juxtaposed a DrugCentral
  contraindication with an Open Targets indication, and 234 juxtaposed
  off-label use with an indication. These cross-source differences are outside
  the DrugCentral indication cohort and have no inferred time direction.
- **10.** Four synthetic conditions were applied to all 4,346 singly matched
  controls. Both rules retain normal observations. The guarded rule defers
  all explicit timeouts and unresolved identifiers. Both rules retire every
  silent omission. This is a deterministic stress test, with no estimate of
  real outage rates or clinical error.

## External evidence checks

- **02–03.** Of 17 FDA accelerated withdrawal rows in the interval, seven
  oncology rows and one other row matched by ingredient. Of 73 European
  withdrawals or revocations, 38 had ingredient matches. The prior 17-edge
  shortlist spans 13 drugs. Its manual selection is replayed via SHA-256
  fingerprints of authority, date, drug ID and disease ID joined with a pipe.
  The replay verifies membership rather than independently rediscovering the
  same selection. Matching uses ingredient strings and limited suffix handling.
  Canada's 696 matching post-market cancellations span 209 names. The UK
  title filter returned zero of 1,486 alerts and could miss other terminology.
- **04.** Prescription archive filenames identified 53,013 label sets, 50,436
  with RxNorm links. A conservative title heuristic matched 3,300 sets to 785
  graph drug names. Select one set per name in descending numeric version order
  with set ID breaking ties, then take the first 40. Version numbers can skip
  and current-product sampling introduces survivorship bias. This is a
  convenience sample. For each endpoint choose the latest published version
  no later than its cutoff. Two lacked an endpoint and three shared the same
  version. Of 35 different-version pairs, 21 had identical case/space-normalised
  indication text and 14 differed. Ten remained after comparing word tokens.
  Only the indications section (LOINC 34067-9) was evaluated.
  For an example of a treatment combination change, see the
  [FDA decision on panitumumab with sotorasib](https://www.fda.gov/drugs/cancer-approvals/fda-approves-sotorasib-panitumumab-kras-g12c-mutated-colorectal-cancer).
- **06.** Events on or before the first cutoff linked to 222 edges by ingredient
  and 45 by literal disease substring. Check subsequent approvals and alternative
  products. Exclude undated records from the temporal comparisons.
- **11.** Across the 17 shortlisted queries, nine yielded trial results first
  posted inside the interval (ten distinct trial IDs). Fifteen yielded Europe
  PMC MED records (116 distinct sampled IDs). Both screens inspect up to ten
  results per query. Publication retrieval does not establish support or refutation.
- **12.** In the later Orange Book, 369 of 616 graph-matched ingredients had
  both active and discontinued products. Purple Book exact-name overlap with
  the graph was unchanged at 106 names. The Orange Book is contextual only,
  because this snapshot postdates the evaluation window.
- **13.** See the union above. New pairs, conflicting sources and commercial
  cancellations are separate cohorts. Keep them out of stale-positive counts.

## Evaluation decision

Compare release-only and identifier-aware baselines on the same independently
labelled cohort as the evidence-aware audit. Include sampled stable controls,
scope changes and incomplete observations. Have a second reviewer independently
label a stratified subset. Prioritise evidence that the earlier scoped claim
actually changed. Keep candidate generation separate from reference labelling.
Precision, recall, F1, false retirement rates and LLM cost-effectiveness remain
unmeasured. Enriched sampling cannot estimate prevalence without a sampling design.
