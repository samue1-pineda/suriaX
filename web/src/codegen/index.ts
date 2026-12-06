// Fachada del codegen: un solo lowering HIR -> WIR y los artefactos que salen de él.

import type { Diagnostic } from "../diagnostics.ts";
import type { Image } from "../hir/link.ts";
import type { Module } from "../hir/schema.ts";
import { lowerImage, lowerModule, type LowerResult } from "../wir/lower.ts";
import { WEB_V1_POLICY, unitTrusted, type Policy } from "../target/policy.ts";
import type { WirModule } from "../wir/wir.ts";
import { emitHostModule, emitJs } from "./js.ts";
import { emitWasm } from "./wasm.ts";
import { emitWat } from "./wat.ts";
import { emitPretty } from "./pretty.ts";

export { emitJs, emitHostModule, toBase64 } from "./js.ts";
export { emitWasm, WasmEmitError } from "./wasm.ts";
export { emitWat } from "./wat.ts";
export { emitPretty } from "./pretty.ts";

export interface CodegenResult {
  /** WIR intermedio: útil para inspeccionarlo o emitir otro artefacto. */
  readonly wir: WirModule | null;
  /** Binario WebAssembly listo para `WebAssembly.instantiate`. */
  readonly wasm: Uint8Array | null;
  /** Módulo ES que embebe e instancia ese binario (el artefacto final). */
  readonly host: string | null;
  /** Implementación equivalente en JS puro, sin WASM (oráculo y respaldo). */
  readonly js: string | null;
  /** El mismo módulo en WebAssembly textual, para leerlo. */
  readonly wat: string | null;
  /** La vista legible del WIR: el mismo árbol, con las expresiones en línea. */
  readonly pretty: string | null;
  readonly diagnostics: readonly Diagnostic[];
  readonly ok: boolean;
}

const EMPTY: Omit<CodegenResult, "diagnostics" | "ok"> = {
  wir: null, wasm: null, host: null, js: null, wat: null, pretty: null,
};

/** Genera todos los artefactos de un módulo HIR ya contenido. */
export function generate(module: Module): CodegenResult {
  return fromLowering(lowerModule(module));
}

/**
 * Igual, partiendo de la imagen ligada: la unidad principal y sus librerías,
 * salvo las confiables de `policy`, que aporta el host.
 */
export function generateFromImage(image: Image,
                                  policy: Policy = WEB_V1_POLICY): CodegenResult {
  return fromLowering(
    lowerImage(image, (alias) => unitTrusted(policy, alias)));
}

function fromLowering(lowered: LowerResult): CodegenResult {
  if (lowered.module === null) {
    return { ...EMPTY, diagnostics: lowered.diagnostics, ok: false };
  }
  const wir = lowered.module;
  const wasm = emitWasm(wir);
  return {
    wir,
    wasm,
    host: emitHostModule(wir, wasm),
    js: emitJs(wir),
    wat: emitWat(wir),
    pretty: emitPretty(wir),
    diagnostics: lowered.diagnostics,
    ok: true,
  };
}
