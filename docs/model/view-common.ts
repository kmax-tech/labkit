// What more than one view of the AreaLifecycle model asks of a model state.
// The charts draw the confirmatory configs; `regChanged` reads the registration
// a confirmatory protocol is held to.

export type V = { [k: string]: any };

const NO_RUN = { status: "none", kind: "none" };

// The newest run's record, or a record with status "none" before any run.
export const newest = (v: V): V => (v.runs === 0 ? NO_RUN : v.rec[v.runs]);

// The answering run as the model's `Answering`: the adopted run, else the
// newest completed one; 0 when there is none.
export const answering = (v: V): number => {
  if (v.adopted !== 0) return v.adopted;
  for (let i = v.runs; i >= 1; i--) if (v.rec[i].status === "completed") return i;
  return 0;
};

// The analysis audit record bound to the answering run, or null without one.
export const auditOf = (v: V): V | null => {
  const a = answering(v);
  return a === 0 ? null : v.aud[a];
};

// An analysis audit exists for the answering run, bound to the current code.
export const auditCurrent = (v: V): boolean => {
  const r = auditOf(v);
  return r !== null && r.state !== "none" && r.code === v.code;
};

// ... and decided, with the review a released BLOCKER owes.
export const auditSettled = (v: V): boolean => {
  const r = auditOf(v);
  return auditCurrent(v) && r!.state === "decided" && (!r!.reviewOwed || r!.reviewed);
};

// Undecided findings stand on some run's record.
export const findingsOpen = (v: V): boolean =>
  Object.values(v.aud as V).some((r: V) => r.state === "findings");

// A review a released BLOCKER owes on the answering run's record is not done.
export const reviewOpen = (v: V): boolean => {
  const r = auditOf(v);
  return r !== null && r.reviewOwed && !r.reviewed;
};

// The adopted run's record; call only with v.adopted !== 0.
export const adoptedRun = (v: V): V => v.rec[v.adopted];

// The registration changed since the first measurement (confirmatory anchor).
export const regChanged = (v: V): boolean => v.first.set && v.first.reg !== v.regVer;
