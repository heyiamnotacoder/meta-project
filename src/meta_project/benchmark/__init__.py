"""`benchmark`: scores the automation against cases with known answers, run by hand for the
paper and never as a CI gate (ADR-0003).

- Back-tests against a Seed (#22, ADR-0008): screening scored against the Seed's own
  included and excluded studies, then extraction and RoB 2 scored against the Seed's own
  data for each included study the pipeline kept.
- RoB agreement with a Seed (`score_rob_agreement`, ADR-0012): raw agreement and Cohen's
  kappa, overall and per domain, with every disagreement and the pipeline's support for it.
- Record Snapshots (#91, ADR-0024): each Living Meta-analysis's Proof of Concept search,
  frozen once so prompt tuning (#89) screens the same records; abstracts are fetched
  again, not committed.
- Reference screening (#92): two reviewers' decisions on every snapshot record, checked
  (`check_decisions`), reconciled into the Maintainer's check list (`reconcile`), settled
  by the Maintainer's verdicts and signed off as the Reference Set (`settle`, #93), then
  split into Batches (`split_into_batches`).
- Screening Tuning Runs (#94, ADR-0027): any screening Prompt Set run on chosen Batches of
  a Record Snapshot and scored against the Reference Set with the back-test's scoring;
  every model reply kept, and Held-out Batches only once, with a locked Prompt Set.
- Extraction Tuning Runs (#99, ADR-0025): any extraction Prompt Set, run on fixed studies
  and scored against the reference extraction and the Seeds' own data; every model reply is
  kept, so a stopped run carries on, and held-out studies need a locked Prompt Set.
- Benchmark runs (#21, ADR-0010): every Dummy Study through Seam 1, scored against its
  known outcome, with each decision rule's coverage, and every NMA engine scored against
  its reference fixtures (Seam 2).
"""

from meta_project.benchmark._back_test import BackTestResult, run_back_test
from meta_project.benchmark._back_test_set import (
    BackTestSet,
    BenchmarkError,
    SeedStudy,
    load_back_test_set,
)
from meta_project.benchmark._batches import (
    Batch,
    Batches,
    read_batches,
    split_into_batches,
    write_batches,
)
from meta_project.benchmark._blind_extraction import NotExtracted
from meta_project.benchmark._catalogue import DUMMY_STUDIES
from meta_project.benchmark._checkpoint import Checkpoint
from meta_project.benchmark._cli import main
from meta_project.benchmark._dummy_studies import (
    DummySource,
    DummyStudy,
    DummyStudyResult,
    NoticeAfterInclusion,
    run_dummy_studies,
)
from meta_project.benchmark._expectations import (
    AllOf,
    AnalysedWithArms,
    AnalysedWithEstimate,
    DummyStudyRun,
    EntersOnly,
    ExcludedByRule,
    Expectation,
    FlaggedConclusionFlip,
    HeldForHuman,
    IncludedAs,
    ListedNotPooled,
    NewTreatmentFor,
    Observation,
    Replaces,
    ScreenedAs,
)
from meta_project.benchmark._extraction_agreement import (
    ExtractionAgreementScore,
    ExtractionPair,
    OutcomeComparison,
    agrees,
    score_extraction,
)
from meta_project.benchmark._extraction_differences import (
    ExtractionDifference,
    compare_extractions,
    read_extraction_check_list,
    write_extraction_check_list,
)
from meta_project.benchmark._extraction_plan import (
    ChangedSource,
    ExtractionPlan,
    LeftOut,
    PlannedStudy,
    SourceStamp,
    plan_reference_extraction,
    read_extraction_plan,
    trials_in_network,
    write_extraction_plan,
    write_source_texts,
)
from meta_project.benchmark._extraction_references import (
    load_reference_extraction,
    reference_treatments,
    seed_reference,
    tuning_network,
)
from meta_project.benchmark._extraction_settling import (
    ExtractionVerdict,
    SettledExtraction,
    agent_verdict_sample,
    read_extraction_verdicts,
    settle_extraction,
    stale_verdicts,
    write_settled_extraction,
)
from meta_project.benchmark._extraction_tuning import (
    ExtractionReference,
    ExtractionTuningResult,
    ReferenceScore,
    TuningStudy,
    Unavailable,
    run_extraction_tuning,
)
from meta_project.benchmark._extractors import (
    Extractor,
    check_extractions,
    extractor_folder,
    read_extractor,
)
from meta_project.benchmark._reconcile import (
    CheckItem,
    CheckList,
    Reviewer,
    Verdict,
    reconcile,
    redraw_check_list,
    write_check_list,
)
from meta_project.benchmark._record_snapshot import (
    LoadedSnapshot,
    RecordSnapshot,
    SnapshotRecord,
    read_record_snapshot,
    snapshot_living_meta_analysis,
)
from meta_project.benchmark._recorded_replies import RecordedReplies
from meta_project.benchmark._reference_set import (
    ReferenceDecision,
    ReferenceSet,
    SignOff,
    check_decisions,
    group_into_studies,
    read_decisions,
    read_reference_set,
    write_reference_set,
)
from meta_project.benchmark._reference_standard import (
    ReferenceStandard,
    ReferenceStudy,
)
from meta_project.benchmark._report import (
    BENCHMARK_FILE,
    BenchmarkSchemaError,
    build_benchmark_site_data,
    extraction_agreement_json,
    write_back_test_report,
    write_benchmark_run_report,
)
from meta_project.benchmark._rob_agreement import (
    Agreement,
    RobAgreementScore,
    RobDisagreement,
    RobPair,
    score_rob_agreement,
)
from meta_project.benchmark._rules import (
    DECISION_RULES,
    RULES,
    DecisionRule,
    RuleCoverage,
    rule_coverage,
)
from meta_project.benchmark._run import BenchmarkRun, run_benchmark
from meta_project.benchmark._scoring import (
    Disagreement,
    Rate,
    RecordVerdict,
    ScreeningScore,
    StageRates,
    score_screening,
)
from meta_project.benchmark._screening_tuning import (
    KindScore,
    ScreeningTuningResult,
    run_screening_tuning,
)
from meta_project.benchmark._seed_study_check import SeedStudyCheck, run_seed_study_check
from meta_project.benchmark._settle import (
    MAINTAINER_FILE,
    MaintainerVerdict,
    read_maintainer_verdicts,
    settle,
)
from meta_project.benchmark._statistics import (
    GemtcSuite,
    NetmetaSuite,
    PendingSuite,
    StataRemlSuite,
    StatisticsSuite,
    SuiteResult,
    run_statistics,
)
from meta_project.benchmark._tuning_report import (
    refuse_second_screening_held_out,
    write_extraction_tuning_report,
    write_screening_tuning_report,
    write_seed_study_check_report,
)
from meta_project.benchmark._worklist import WorklistChunk, WorklistEntry, worklist_chunks

__all__ = [
    "BENCHMARK_FILE",
    "DECISION_RULES",
    "DUMMY_STUDIES",
    "MAINTAINER_FILE",
    "RULES",
    "Agreement",
    "AllOf",
    "AnalysedWithArms",
    "AnalysedWithEstimate",
    "BackTestResult",
    "BackTestSet",
    "Batch",
    "Batches",
    "BenchmarkError",
    "BenchmarkRun",
    "BenchmarkSchemaError",
    "ChangedSource",
    "CheckItem",
    "CheckList",
    "Checkpoint",
    "DecisionRule",
    "Disagreement",
    "DummySource",
    "DummyStudy",
    "DummyStudyResult",
    "DummyStudyRun",
    "EntersOnly",
    "ExcludedByRule",
    "Expectation",
    "ExtractionAgreementScore",
    "ExtractionDifference",
    "ExtractionPair",
    "ExtractionPlan",
    "ExtractionReference",
    "ExtractionTuningResult",
    "ExtractionVerdict",
    "Extractor",
    "FlaggedConclusionFlip",
    "GemtcSuite",
    "HeldForHuman",
    "IncludedAs",
    "KindScore",
    "LeftOut",
    "ListedNotPooled",
    "LoadedSnapshot",
    "MaintainerVerdict",
    "NetmetaSuite",
    "NewTreatmentFor",
    "NotExtracted",
    "NoticeAfterInclusion",
    "Observation",
    "OutcomeComparison",
    "PendingSuite",
    "PlannedStudy",
    "Rate",
    "RecordSnapshot",
    "RecordVerdict",
    "RecordedReplies",
    "ReferenceDecision",
    "ReferenceScore",
    "ReferenceSet",
    "ReferenceStandard",
    "ReferenceStudy",
    "Replaces",
    "Reviewer",
    "RobAgreementScore",
    "RobDisagreement",
    "RobPair",
    "RuleCoverage",
    "ScreenedAs",
    "ScreeningScore",
    "ScreeningTuningResult",
    "SeedStudy",
    "SeedStudyCheck",
    "SettledExtraction",
    "SignOff",
    "SnapshotRecord",
    "SourceStamp",
    "StageRates",
    "StataRemlSuite",
    "StatisticsSuite",
    "SuiteResult",
    "TuningStudy",
    "Unavailable",
    "Verdict",
    "WorklistChunk",
    "WorklistEntry",
    "agent_verdict_sample",
    "agrees",
    "build_benchmark_site_data",
    "check_decisions",
    "check_extractions",
    "compare_extractions",
    "extraction_agreement_json",
    "extractor_folder",
    "group_into_studies",
    "load_back_test_set",
    "load_reference_extraction",
    "main",
    "plan_reference_extraction",
    "read_batches",
    "read_decisions",
    "read_extraction_check_list",
    "read_extraction_plan",
    "read_extraction_verdicts",
    "read_extractor",
    "read_maintainer_verdicts",
    "read_record_snapshot",
    "read_reference_set",
    "reconcile",
    "redraw_check_list",
    "reference_treatments",
    "refuse_second_screening_held_out",
    "rule_coverage",
    "run_back_test",
    "run_benchmark",
    "run_dummy_studies",
    "run_extraction_tuning",
    "run_screening_tuning",
    "run_seed_study_check",
    "run_statistics",
    "score_extraction",
    "score_rob_agreement",
    "score_screening",
    "seed_reference",
    "settle",
    "settle_extraction",
    "snapshot_living_meta_analysis",
    "split_into_batches",
    "stale_verdicts",
    "trials_in_network",
    "tuning_network",
    "worklist_chunks",
    "write_back_test_report",
    "write_batches",
    "write_benchmark_run_report",
    "write_check_list",
    "write_extraction_check_list",
    "write_extraction_plan",
    "write_extraction_tuning_report",
    "write_reference_set",
    "write_screening_tuning_report",
    "write_seed_study_check_report",
    "write_settled_extraction",
    "write_source_texts",
]
