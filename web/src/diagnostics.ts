// Diagnósticos del backend web (`WEBxxx`), con la forma de `CompilerError.to_dict()` del frontend.

/** Severidades del proyecto (espejo de `error_handler/error.py`). */
export const Severity = {
  CRITICAL: "critical",
  WARNING: "warning",
  NOTE: "note",
} as const;
export type Severity = (typeof Severity)[keyof typeof Severity];

/**
 * Códigos del target web: `WEB0xx` contención (lo que el target no ejecuta),
 * `WEB1xx` alcance del codegen (lo que aún no traduce), `WEB9xx` lector.
 */
export const WebCode = {
  /** `.phir` ilegible o `schema_version` no soportada. */
  DECODE: "WEB900",
  /** Nodo del HIR sin variante de `oneof`: HIR malformado o de un frontend más nuevo. */
  MALFORMED_NODE: "WEB901",

  /** `#extern cpp { ... }`: no hay toolchain C++ en el navegador. */
  EXTERN_CPP: "WEB001",
  /** Tipo puntero (`ptr T` / `ptr mutable T`) en una firma o binding. */
  POINTER_TYPE: "WEB002",
  /** `&x`: JS no tiene direcciones. */
  ADDRESS_OF: "WEB003",
  /** `free x;`: sin modelo de memoria manual en el target web. */
  FREE: "WEB004",
  /** Hook de memoria (`__free__` / `__sizeof__`). */
  MEMORY_HOOK: "WEB005",
  /** `move x;` (y `Symbol.moved_at`). */
  MOVE: "WEB006",
  /** Librería fuera de la allowlist del target. */
  LIBRARY_DENIED: "WEB007",
  /** `sizeof(T)`: depende del layout nativo. */
  SIZEOF: "WEB008",

  // --- WEB1xx: alcance del codegen (WIR -> wasm/js) ---------------------- //

  /** Construcción fuera del subconjunto que el codegen v1 traduce. */
  CODEGEN_UNSUPPORTED: "WEB100",
  /**
   * Tipo que el WIR no representa: int, float, bool, char, void, `str` y los
   * `enum` SIN payload sí caben; un struct o un puntero, no.
   */
  CODEGEN_TYPE: "WEB101",
  /**
   * Cadena CALCULADA (`a + b`, `cast<str>(x)`) donde hace falta su valor, o
   * comparación de orden entre cadenas. Las constantes sí son valores.
   */
  CODEGEN_STRING: "WEB102",
  /**
   * Función usada como VALOR (tipo `fn(A) -> R`). Se reporta en la contención
   * con cualquier política: ni `--unrestricted` la deja pasar.
   */
  FUNCTION_VALUE: "WEB103",
  /**
   * `lambda (A a) -> R: ...`. Como `WEB103`, con cualquier política; va en
   * lugar de `WEB103` en la posición de la lambda.
   */
  LAMBDA: "WEB104",
} as const;
export type WebCode = (typeof WebCode)[keyof typeof WebCode];

/** Un diagnóstico del backend web. */
export interface Diagnostic {
  readonly code: string;
  readonly message: string;
  /** 1-based; `0` cuando el nodo del HIR no transporta posición. */
  readonly line: number;
  /** 1-based; `0` cuando el nodo del HIR no transporta posición. */
  readonly column: number;
  /** Fuente `.srcx`/`.libsrx` de origen (`Module.source_file`). */
  readonly file: string;
  readonly severity: Severity;
  /** Fase que lo levantó: siempre `"web"` (para agrupar en el editor). */
  readonly phase: "web";
}

/** Posición mínima que comparte todo nodo del HIR. */
export interface HasPos {
  readonly ln: number;
  readonly col: number;
}

/** Acumulador de diagnósticos: las pasadas dicen qué está mal y dónde, no cómo se reporta. */
export class DiagnosticBag {
  readonly #items: Diagnostic[] = [];
  readonly #file: string;

  // sin 'parameter properties' (`constructor(private x)`) en el paquete: no
  // son sintaxis borrable.
  constructor(file: string) {
    this.#file = file;
  }

  /** Diagnósticos acumulados, en orden de descubrimiento. */
  get items(): readonly Diagnostic[] {
    return this.#items;
  }

  get length(): number {
    return this.#items.length;
  }

  /** ¿Hay al menos un diagnóstico que impide continuar? */
  get hasCritical(): boolean {
    return this.#items.some((d) => d.severity === Severity.CRITICAL);
  }

  add(
    code: string,
    message: string,
    pos: HasPos | null,
    severity: Severity = Severity.CRITICAL,
  ): void {
    this.#items.push({
      code,
      message,
      line: pos?.ln ?? 0,
      column: pos?.col ?? 0,
      file: this.#file,
      severity,
      phase: "web",
    });
  }
}

/** Una línea legible por humanos (CLI). */
export function formatDiagnostic(d: Diagnostic): string {
  const where = d.line > 0 ? `${d.file}:${d.line}:${d.column}` : d.file;
  return `[${d.severity}] ${d.code}: ${d.message}  (${where})`;
}
