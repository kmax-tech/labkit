// Level 2 of the AreaLifecycle model: the gates of one repeat cost, and what
// the last commit holds.

import { type V, answering, auditSettled, newest } from "./view-common.ts";

const before = (v: V): string => {
  if (v.reg === "open") return "Registration open";
  if (v.preflight === "findings") return "Preflight audit open";
  if (v.frozen) return "Frozen";
  return "Registered";
};

const work = (v: V): string => {
  if (v.runs === 0) return before(v);
  if (newest(v).status === "running" && newest(v).kind === "measurement") return "Measuring";
  if (v.adopted !== 0) return v.reportReviewed ? "Adopted, report reviewed" : "Adopted";
  const a = answering(v);
  if (a === 0 || v.rec[a].kind === "probe") return before(v);
  if (auditSettled(v)) return "Ready to adopt";
  return "Measured, audit open";
};

const commit = (c: V): string => {
  if (c.adopted !== 0) return "Commit: adopted number";
  if (c.runs > 0) return "Commit: a run, no adopted number";
  return c.reg === "written" ? "Commit: registration" : "Commit: nothing";
};

export const state = (v: V) => ({ Work: work(v), "Last commit": commit(v.commit) });

const LABELS: { [action: string]: string } = {
  WriteRegistration: "protocol-fill writes the registration",
  PreflightAudit: "labkit-audit --mode preflight",
  DecidePreflight: "labkit-audit --decide (preflight)",
  Freeze: "protocol-fill --freeze",
  StartMeasurement: "you start a measurement",
  RunCompletes: "the run completes",
  RunCrashes: "the run crashes",
  AnalysisAudit: "labkit-audit --mode analysis",
  Decide: "labkit-audit --decide / --review",
  DecisionReview: "labkit-audit --decide / --review",
  Adopt: "labkit-adopt",
  ReportReview: "labkit-audit --report-review",
  Withdraw: "protocol-fill --withdraw",
  Commit: "git commit (hook passes)",
};

// A withdrawal after the audit was run again lands in "Measured, audit open";
// that path is drawn at level 3 only.
export const step = (action: string, _from: V, to: V) =>
  action === "Withdraw" && work(to) === "Measured, audit open" ? null : LABELS[action] ?? action;

export const title = "One labkit area: the gates and the last commit";
