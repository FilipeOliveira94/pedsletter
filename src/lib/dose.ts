// The dose regex from src/config/dose-patterns.json (F1-04, F0-11). The edition
// body (src/markdown/mark-doses.ts) and the feed summary (F1-08) both mark its
// matches; F2-13's Python screen reads the same file.
import dosePatterns from "../config/dose-patterns.json";

export const DOSE = new RegExp(dosePatterns.patterns.map((p) => `(?:${p})`).join("|"), `g${dosePatterns.flags}`);
