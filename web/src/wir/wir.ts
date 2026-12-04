// WIR: el IR del target web, un árbol tipado para una máquina de pila con control estructurado.

/** Tipos de valor del WIR: los mismos que WebAssembly, menos `f32`. */
export const WirType = {
  VOID: 0,
  /** `bool` de suriaX (y los índices/longitudes de las cadenas). */
  I32: 1,
  /** `int` de suriaX: 64 bits con signo. */
  I64: 2,
  /** `float` de suriaX. */
  F64: 3,
} as const;
export type WirType = (typeof WirType)[keyof typeof WirType];

export const WIR_TYPE_NAMES: ReadonlyMap<WirType, string> = new Map([
  [WirType.VOID, "void"],
  [WirType.I32, "i32"],
  [WirType.I64, "i64"],
  [WirType.F64, "f64"],
]);

/** Operadores binarios del WIR. El TIPO va en el nodo, no en el operador. */
export const WirBinOp = {
  ADD: "add",
  SUB: "sub",
  MUL: "mul",
  /** División con signo para enteros. */
  DIV: "div",
  /** Resto con signo para enteros. */
  REM: "rem",
  EQ: "eq",
  NE: "ne",
  LT: "lt",
  LE: "le",
  GT: "gt",
  GE: "ge",
  AND: "and",
  OR: "or",
} as const;
export type WirBinOp = (typeof WirBinOp)[keyof typeof WirBinOp];

/** ¿El operador produce un booleano (i32) en vez del tipo de sus operandos? */
export function isComparison(op: WirBinOp): boolean {
  return op === WirBinOp.EQ || op === WirBinOp.NE || op === WirBinOp.LT ||
         op === WirBinOp.LE || op === WirBinOp.GT || op === WirBinOp.GE;
}

export const WirUnOp = {
  /** Negación aritmética. */
  NEG: "neg",
  /** Negación lógica (`not`). */
  NOT: "not",
} as const;
export type WirUnOp = (typeof WirUnOp)[keyof typeof WirUnOp];

/** Posición en el fuente, conservada para diagnósticos del backend. */
export interface WirPos {
  readonly ln: number;
  readonly col: number;
}

// --------------------------------------------------------------------------- //
// expresiones
// --------------------------------------------------------------------------- //

/**
 * Toda expresión del WIR lleva su TIPO resuelto: ningún backend infiere
 * nada. Es la diferencia práctica con el HIR, donde `restype` puede faltar.
 */
export type WirExpr =
  | { readonly kind: "const"; readonly type: WirType; readonly value: bigint | number }
  | { readonly kind: "local.get"; readonly type: WirType; readonly index: number }
  | {
      readonly kind: "binary";
      readonly type: WirType;
      readonly op: WirBinOp;
      /** Tipo de los OPERANDOS (en una comparación no es el del resultado). */
      readonly operandType: WirType;
      readonly left: WirExpr;
      readonly right: WirExpr;
    }
  | {
      readonly kind: "unary";
      readonly type: WirType;
      readonly op: WirUnOp;
      readonly operand: WirExpr;
    }
  /** Llamada a una función del propio módulo, por índice. */
  | {
      readonly kind: "call";
      readonly type: WirType;
      readonly func: number;
      readonly args: readonly WirExpr[];
    }
  /** Llamada a una primitiva del host (`__write__`), por índice de import. */
  | {
      readonly kind: "call.host";
      readonly type: WirType;
      readonly host: number;
      readonly args: readonly WirExpr[];
    }
  /**
   * Varias expresiones en orden; el valor es el de la última. Así se imprime
   * un f-string: escribiendo sus segmentos en orden, sin construir la cadena.
   */
  | {
      readonly kind: "seq";
      readonly type: WirType;
      readonly exprs: readonly WirExpr[];
    }
  /**
   * `and` / `or` de cortocircuito: el lado derecho solo se evalúa si hace
   * falta, así que no es un `binary`.
   */
  | {
      readonly kind: "logical";
      readonly type: WirType;
      readonly op: "and" | "or";
      readonly left: WirExpr;
      readonly right: WirExpr;
    }
  /**
   * `cast<T>(x)` entre tipos numéricos. Lleva el tipo de origen porque la
   * instrucción depende de los dos (`i64 -> f64` no es `f64 -> i64`).
   */
  | {
      readonly kind: "convert";
      readonly type: WirType;
      readonly from: WirType;
      readonly value: WirExpr;
    }
  /** Lectura de una variable de módulo (`WirModule.globals`). */
  | {
      readonly kind: "global.get";
      readonly type: WirType;
      readonly index: number;
    };

// --------------------------------------------------------------------------- //
// sentencias
// --------------------------------------------------------------------------- //

/** Las sentencias del WIR son un árbol con control estructurado, no bloques básicos. */
export type WirStmt =
  /** Declaración o asignación: `local[index] = value`. */
  | { readonly kind: "local.set"; readonly pos: WirPos; readonly index: number; readonly value: WirExpr }
  /** Escritura de una variable de módulo. */
  | { readonly kind: "global.set"; readonly pos: WirPos; readonly index: number; readonly value: WirExpr }
  /** Expresión evaluada por sus efectos; su resultado se descarta. */
  | { readonly kind: "drop"; readonly pos: WirPos; readonly value: WirExpr }
  | { readonly kind: "return"; readonly pos: WirPos; readonly value: WirExpr | null }
  | {
      readonly kind: "if";
      readonly pos: WirPos;
      readonly condition: WirExpr;
      readonly then: readonly WirStmt[];
      /** Vacío si no hay `else` (un `else if` se anida aquí). */
      readonly otherwise: readonly WirStmt[];
    }
  | {
      readonly kind: "while";
      readonly pos: WirPos;
      readonly condition: WirExpr;
      readonly body: readonly WirStmt[];
    }
  /** `break`: sale del bucle más interno. */
  | { readonly kind: "break"; readonly pos: WirPos }
  /** `continue`: vuelve a evaluar la condición del bucle más interno. */
  | { readonly kind: "continue"; readonly pos: WirPos };

// --------------------------------------------------------------------------- //
// módulo
// --------------------------------------------------------------------------- //

/** Un local (parámetro o variable) ya numerado. */
export interface WirLocal {
  /** Nombre original: solo para el WAT y los mensajes. */
  readonly name: string;
  readonly type: WirType;
}

export interface WirFunc {
  readonly name: string;
  readonly params: readonly WirLocal[];
  /** Locales declarados, DESPUÉS de los parámetros (índices correlativos). */
  readonly locals: readonly WirLocal[];
  readonly result: WirType;
  readonly body: readonly WirStmt[];
  /** Se exporta al host (todas las funciones de usuario, hoy). */
  readonly exported: boolean;
}

/** Primitiva que aporta el host (JS), no el programa. */
export interface WirHostImport {
  /** Módulo de import de WASM (`env`). */
  readonly module: string;
  readonly name: string;
  readonly params: readonly WirType[];
  readonly result: WirType;
}

/** Constante de cadena colocada en la memoria lineal. */
export interface WirString {
  readonly offset: number;
  readonly bytes: Uint8Array;
  /** Texto original, para el WAT y el JS legible. */
  readonly text: string;
}

export interface WirModule {
  /** `.srcx` de origen (diagnósticos y cabecera de los artefactos). */
  readonly source: string;
  readonly imports: readonly WirHostImport[];
  readonly funcs: readonly WirFunc[];
  readonly strings: readonly WirString[];
  /** Variables de nivel de módulo: globales de WASM, no locales de `__module_init`. */
  readonly globals: readonly WirGlobal[];
  /** Bytes de memoria lineal que ocupan las cadenas. */
  readonly dataSize: number;
  /** Índice de `main`, o `null` si el programa no la declara. */
  readonly entry: number | null;
  /**
   * Índice del `__module_init` sintético: las sentencias de nivel de módulo
   * (las que el intérprete ejecuta antes de `main`) agrupadas en una función.
   */
  readonly init: number | null;
}

/**
 * Una variable de módulo. Un `const` del programa sale con `mutable: false` y
 * el validador de WASM rechaza un `global.set` sobre ella.
 */
export interface WirGlobal {
  readonly name: string;
  readonly type: WirType;
  readonly mutable: boolean;
  /** Valor INICIAL: WASM solo admite una constante aquí. */
  readonly init: bigint | number;
}

/** Índice de una función en `WirModule.funcs` a partir de su nombre. */
export function findFunc(module: WirModule, name: string): number | null {
  const index = module.funcs.findIndex((f) => f.name === name);
  return index < 0 ? null : index;
}

/** Nombre legible de un tipo (WAT, mensajes). */
export function typeName(type: WirType): string {
  return WIR_TYPE_NAMES.get(type) ?? "?";
}
