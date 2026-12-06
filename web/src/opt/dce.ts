// DCE sobre el HIR: declaraciones inalcanzables, código tras un terminador, expresiones sin
// efectos y locales nunca leídas, hasta el punto fijo. Toda llamada se trata como impura.

export { DEFAULT_MAX_ROUNDS, type DceOptions, type DceStats, type DceResult } from "./dce/options.ts";
export { isPure } from "./dce/purity.ts";
export { crossUnitRoots, eliminateDeadCode } from "./dce/pass.ts";
export { type ImageDceResult, eliminateDeadCodeInImage, formatStats } from "./dce/image.ts";
