// Level 1 of the AreaLifecycle model: the phases of one area, no commit column.

import { type V, answering, auditSettled } from "./view-common.ts";

const measured = (v: V): boolean => {
  const a = answering(v);
  return a !== 0 && v.rec[a].kind === "measurement";
};

export const state = (v: V): string => {
  if (v.adopted !== 0) return v.reportReviewed ? "Reported" : "Adopted";
  if (measured(v)) return auditSettled(v) ? "Audited" : "Measured";
  return v.reg === "written" ? "Registered" : "Registering";
};

const LABELS: { [action: string]: string } = {
  WriteRegistration: "you write the registration",
  RunCompletes: "the measurement completes",
  AnalysisAudit: "you run the analysis audit again",
  Decide: "its findings are decided",
  DecisionReview: "the decision review upholds them",
  Adopt: "you adopt the number",
  ReportReview: "the report review passes",
  Withdraw: "you withdraw the number",
};

// A withdrawal after the audit was run again lands in "Measured"; that path is
// shown at level 3, here only the withdrawal back to "Audited" is drawn.
export const step = (action: string, _from: V, to: V) =>
  action === "Withdraw" && state(to) === "Measured" ? null : LABELS[action] ?? action;

export const title = "One labkit area: the phases";
