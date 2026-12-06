// Lo que comparten las partes del lector: versiones de esquema, error de carga y nodos de relleno.
import { type Expr, HookKind, type Stmt, type SymbolInfo, SymbolKind } from "../schema.ts";


/**
 * Versiones de esquema que este lector interpreta; las mismas que
 * `runtime/interpreter/loader.SUPPORTED_SCHEMA_VERSIONS`. El 1 (tipos inline)
 * se decodifica a las mismas formas que el 2.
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
 * Un submensaje obligatorio que no llegó se sustituye por un nodo `none`, que
 * la contención reporta como `WEB901`; el resto del árbol se sigue leyendo.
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
