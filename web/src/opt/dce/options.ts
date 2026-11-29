/**
 * Las opciones, las estadísticas y los contadores de una pasada.
 */
import type { Module } from "../../hir/schema.ts";


/** Tope de rondas de punto fijo. */
export const DEFAULT_MAX_ROUNDS = 8;

export interface DceOptions {
  /** Función de entrada. `"main"` por defecto. */
  readonly entry?: string;
  /**
   * Nombres que hay que conservar aunque nadie los referencie desde este
   * módulo: los exports que otra unidad usa. Si se omite en una unidad de
   * librería (la que trae un `#export`), se conservan TODAS sus funciones —
   * la visibilidad (`public`/`private`) no viaja en el HIR v1, así que el
   * único supuesto seguro es que cualquiera puede ser llamada desde fuera.
   * Usa {@link crossUnitRoots} para calcular la lista exacta.
   */
  readonly roots?: readonly string[];
  /** Conservar los bloques `test "..." { }`. `false` por defecto. */
  readonly keepTests?: boolean;
  /**
   * Conservar todo cuerpo de hook cuyo tipo dueño sobreviva. `true` por
   * defecto: los hooks se despachan dinámicamente (`print(x)` decide en
   * runtime), así que la alcanzabilidad estática no los ve.
   */
  readonly keepHooks?: boolean;
  readonly maxRounds?: number;
}

/** Qué se eliminó (para el reporte de la CLI y para los tests). */
export interface DceStats {
  readonly functions: number;
  readonly structs: number;
  readonly enums: number;
  readonly tests: number;
  /** Sentencias tras un terminador. */
  readonly unreachableStatements: number;
  /** `ExprStmt` sin efectos observables. */
  readonly pureStatements: number;
  /** `VarDecl` locales nunca leídas. */
  readonly deadVars: number;
  /** Símbolos retirados de la tabla. */
  readonly symbols: number;
  readonly rounds: number;
  /** Nombres de las declaraciones eliminadas, en orden. */
  readonly removed: readonly string[];
}

export interface DceResult {
  readonly module: Module;
  readonly stats: DceStats;
}

export interface Counters {
  functions: number;
  structs: number;
  enums: number;
  tests: number;
  unreachableStatements: number;
  pureStatements: number;
  deadVars: number;
  symbols: number;
  removed: string[];
}

export function newCounters(): Counters {
  return {
    functions: 0, structs: 0, enums: 0, tests: 0,
    unreachableStatements: 0, pureStatements: 0, deadVars: 0, symbols: 0,
    removed: [],
  };
}
