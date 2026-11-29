/**
 * La pasada sobre la IMAGEN completa (el main y sus librerías) y el resumen.
 */
import { Image, Unit } from "../../hir/link.ts";
import type { DceOptions, DceStats } from "./options.ts";
import { crossUnitRoots, eliminateDeadCode } from "./pass.ts";

// --------------------------------------------------------------------------- //
// imagen completa
// --------------------------------------------------------------------------- //

export interface ImageDceResult {
  readonly image: Image;
  /** Estadísticas por alias de unidad (`""` = la principal). */
  readonly stats: ReadonlyMap<string, DceStats>;
}

/**
 * DCE sobre la imagen ligada: la unidad principal desde su `entry`, y cada
 * librería desde los nombres que el resto de la imagen realmente usa
 * ({@link crossUnitRoots}). Es donde el DCE rinde de verdad en el web —
 * una unidad de librería aporta todo su contenido y el programa usa una
 * función.
 */
export function eliminateDeadCodeInImage(
  image: Image,
  options: DceOptions = {},
): ImageDceResult {
  const stats = new Map<string, DceStats>();

  const mainResult = eliminateDeadCode(image.main.module, options);
  stats.set("", mainResult.stats);
  const main = new Unit(image.main.alias, image.main.path, mainResult.module);

  const units = new Map<string, Unit>();
  for (const [alias, unit] of image.units) {
    const result = eliminateDeadCode(unit.module, {
      ...options,
      roots: options.roots ?? crossUnitRoots(image, alias),
    });
    stats.set(alias, result.stats);
    units.set(alias, new Unit(alias, unit.path, result.module));
  }

  return { image: new Image(main, units), stats };
}

/** Resumen de una línea por unidad, para la CLI. */
export function formatStats(stats: DceStats): string {
  return (
    `${stats.functions} fn, ${stats.structs} struct, ${stats.enums} enum, ` +
    `${stats.tests} test · ${stats.unreachableStatements} sentencias inalcanzables, ` +
    `${stats.pureStatements} sin efectos, ${stats.deadVars} variables muertas, ` +
    `${stats.symbols} símbolos (${stats.rounds} rondas)`
  );
}
