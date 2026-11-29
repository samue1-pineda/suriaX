/**
 * Lo que comparten las partes del lector: las versiones de esquema que acepta,
 * el error de carga y los nodos de relleno de un campo requerido ausente.
 */
import { type Expr, HookKind, type Stmt, type SymbolInfo, SymbolKind } from "../schema.ts";


/**
 * Versiones de esquema que este lector sabe interpretar. Misma lista y
 * misma política que `runtime/interpreter/loader.SUPPORTED_SCHEMA_VERSIONS`:
 * un HIR de una versión futura se RECHAZA en vez de malinterpretarse.
 *
 * El 1 (tipos INLINE, sin pool) es el rollback del esquema versionado (ver la
 * cabecera de `hir.proto`): se decodifica a las MISMAS formas que el 2, así
 * que nada después del decodificador sabe cuál llegó.
 */
export const SUPPORTED_SCHEMA_VERSIONS: ReadonlySet<number> = new Set([1, 2]);

/** El `.phir` no pudo cargarse: bytes corruptos o esquema no soportado. */
export class HIRLoadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "HIRLoadError";
  }
}

// --------------------------------------------------------------------------- //
// placeholders de campos requeridos ausentes
// --------------------------------------------------------------------------- //

/**
 * Un submensaje obligatorio que no llegó (HIR malformado) NO se adivina: se
 * sustituye por un nodo `none` que el módulo de restricciones reporta como
 * `WEB901`. Así el resto del árbol se sigue leyendo y el usuario recibe
 * TODOS los problemas de una vez, en lugar de un `null` que revienta tres
 * fases más adelante.
 */
export const MISSING_EXPR: Expr = { ln: 0, col: 0, restype: null, node: { case: "none" } };
export const MISSING_STMT: Stmt = { ln: 0, col: 0, node: { case: "none" } };

export function emptySymbol(name: string): SymbolInfo {
  return {
    name,
    kind: SymbolKind.SYMBOL_UNSPECIFIED,
    ln: 0,
    col: 0,
    type: null,
    mutable: false,
    movedAt: 0,
    paramTypes: [],
    members: new Map(),
    hookKind: HookKind.HOOK_UNSPECIFIED,
    hookOwner: "",
  };
}
