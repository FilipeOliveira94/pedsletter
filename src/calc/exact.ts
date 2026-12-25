// The one rounding correction of the calculators (PDL-213). Floating point can
// store a half just below itself ((150.07 + 152.23 + 13) ÷ 2 = 157.6499…), and
// the result would then show 157,6 instead of 157,7.

/** The decimals in use. A table, because `10 ** n` may be inexact in some browsers. */
const SCALE = { 9: 1e9, 11: 1e11 } as const;

/**
 * Drops floating-point error by rounding to `decimals`, far past what is shown.
 * Each definition picks a number that keeps every true value of its formula on
 * the right side of a shown half. Values must stay below about 9 million with 9
 * decimals and 90 thousand with 11, where doubles run out of digits.
 */
export function exact(value: number, decimals: keyof typeof SCALE): number {
  const scale = SCALE[decimals];
  return Math.round(value * scale) / scale;
}
