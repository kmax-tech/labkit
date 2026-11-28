// Level 3b of the AreaLifecycle model: what a change after the adoption does to
// the adopted number, and what the last commit then holds. Everything before the
// adoption is one state, so a withdrawal is one arrow.

import { type V, adoptedRun, regChanged } from "./view-common.ts";

const work = (v: V): string => {
  if (v.adopted === 0) return "Not adopted";
  const r = adoptedRun(v);
  if (r.code !== v.code) return "Adopted, code changed since the run";
  if (r.data !== v.data) return "Adopted, outside input changed";
  if (r.areaData !== v.areaData) return "Adopted, area input changed";
  if (regChanged(v)) return "Adopted, registration changed";
  return v.reportReviewed ? "Adopted, report reviewed" : "Adopted, report review owed";
};

// "Commit: number on changed code" and "... on changed input" are reached by no
// model state while the rules hold; they would show if a guard broke.
const commit = (c: V): string => {
  if (c.adopted === 0) return "Commit: no adopted number";
  const r = adoptedRun(c);
  if (r.code !== c.code) return "Commit: number on changed code";
  if (r.data !== c.data || r.areaData !== c.areaData) return "Commit: number on changed input";
  return "Commit: adopted number, reviewed";
};

export const state = (v: V) => ({ Work: work(v), "Last commit": commit(v.commit) });

const LABELS: { [action: string]: string } = {
  Adopt: "labkit-adopt",
  ReportReview: "labkit-audit --report-review",
  Withdraw: "protocol-fill --withdraw",
  EditCode: "you change the code",
  EditOutsideData: "you change a data file outside the area",
  EditAreaData: "you change a data file in the area",
  WriteRegistration: "protocol-fill writes the registration",
  EditClaim: "you rewrite the Conclusion",
  Commit: "git commit (hook passes)",
};

export const step = (action: string, _from: V, _to: V) => LABELS[action] ?? action;

export const title = "One labkit area: changes after the adoption";
