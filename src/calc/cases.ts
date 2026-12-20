// Reference case runner (PDL-55): stub, the tests come first.
import type { Calculator, Case, CaseFile } from "./contract.ts";

export interface OutputCheck {
  readonly output: string;
  readonly value: number | undefined;
  readonly expected: number;
  readonly difference: number;
  readonly tolerance: number;
  readonly ok: boolean;
}

export type CaseRun =
  | { readonly kind: "pass" | "mismatch" | "suspended"; readonly checks: readonly OutputCheck[] }
  | { readonly kind: "blocked"; readonly detail: string };

export function maxTolerance(_decimals: number): number {
  throw new Error("not implemented");
}

export function checkCaseFile(_def: Calculator, _raw: unknown): CaseFile {
  throw new Error("not implemented");
}

export function runCase(_def: Calculator, _c: Case): CaseRun {
  throw new Error("not implemented");
}
