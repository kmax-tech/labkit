// What more than one view of the AreaLifecycle model asks of a model state.

export type V = { [k: string]: any };

// The analysis audit is bound to the newest run and the current code.
export const auditCurrent = (v: V): boolean =>
  v.auditAt.run === v.runs && v.auditAt.code === v.code;

// ... and decided, with the review a released BLOCKER owes.
export const auditSettled = (v: V): boolean =>
  auditCurrent(v) && v.audit === "decided" && (!v.reviewOwed || v.reviewed);
