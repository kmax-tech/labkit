// Level 3a of the AreaLifecycle model: every command and gate of one repeat
// cost without edits; one region for the work in the tree, one for what the
// last commit holds. Changes after the adoption are level 3b.

import {
  type V, adoptedRun, answering, auditCurrent, auditOf, newest, regChanged, reviewOpen,
} from "./view-common.ts";

// The states and labels for a changed code, input or registration are reached
// only on a config with edits (LANE-1run-1edit, LANE-2runs); the 3a charts draw
// LANE-1run, where they stay empty. They are kept so that the view also reads
// an edit config.

const before = (v: V): string => {
  if (v.reg === "open") return "Registration open";
  if (v.preflight === "findings") return "Preflight findings undecided";
  if (v.frozen) return "Frozen, nothing measured";
  if (v.preflight === "decided") return "Preflight decided, not frozen";
  return "Registered, nothing measured";
};

const work = (v: V): string => {
  if (v.runs === 0) return before(v);
  const n = newest(v);
  if (n.status === "running")
    return n.kind === "probe" ? "Probe in progress" : "Measurement in progress";
  if (n.status === "crashed" && v.adopted === 0) return "Newest run crashed";
  if (v.adopted !== 0) {
    const r = adoptedRun(v);
    if (r.code !== v.code) return "Adopted, code changed since the run";
    if (r.data !== v.data) return "Adopted, input changed since the run";
    if (regChanged(v)) return "Adopted, registration changed";
    return v.reportReviewed ? "Adopted, report reviewed" : "Adopted, report review owed";
  }
  if (v.rec[answering(v)].kind === "probe") return "Probe completed";
  if (!auditCurrent(v)) return "Measured, not audited";
  if (auditOf(v)!.state === "findings") return "Audit findings undecided";
  if (reviewOpen(v)) return "Decision review owed";
  return "Ready to adopt";
};

const commit = (c: V): string => {
  if (c.runs === 0) return c.reg === "written" ? "Commit: registration" : "Commit: nothing registered";
  if (c.adopted !== 0) {
    if (adoptedRun(c).code !== c.code) return "Commit: number on changed code";
    if (adoptedRun(c).data !== c.data) return "Commit: number on changed input";
    return "Commit: adopted number, reviewed";
  }
  if (c.report === "progress") return "Commit: progress account";
  if (c.report === "handover") return "Commit: handover";
  return "Commit: run, no report";
};

export const state = (v: V) => ({ Work: work(v), "Last commit": commit(v.commit) });

const LABELS: { [action: string]: string } = {
  WriteRegistration: "protocol-fill writes the registration",
  PreflightAudit: "labkit-audit --mode preflight",
  DecidePreflight: "labkit-audit --decide (preflight)",
  Freeze: "protocol-fill --freeze",
  EditCode: "you change the code",
  EditOutsideData: "you change a data file outside the area",
  StartMeasurement: "you start a measurement",
  StartProbe: "you start a probe",
  RunCompletes: "the run completes",
  RunCrashes: "the run crashes",
  AnalysisAudit: "labkit-audit --mode analysis",
  Decide: "labkit-audit --decide",
  DecisionReview: "labkit-audit --review",
  Adopt: "labkit-adopt",
  ReportReview: "labkit-audit --report-review",
  ProgressAccount: "protocol-fill --discuss",
  Withdraw: "protocol-fill --withdraw",
  Handover: "protocol-fill --handover",
  Commit: "git commit (hook passes)",
};

// TLC names both starts by their shared operator StartAs; the run's kind tells them apart
export const step = (action: string, _from: V, to: V) =>
  action === "StartAs"
    ? newest(to).kind === "probe" ? LABELS.StartProbe : LABELS.StartMeasurement
    : LABELS[action] ?? action;

export const title = "One labkit area: every command, gate and commit";
