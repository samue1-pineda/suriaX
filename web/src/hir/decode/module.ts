/**
 * La raíz: el cuerpo del Module y las dos entradas públicas, decodeModule
 * (sin validar) y loadModule (valida schema_version, fail-fast).
 */
import { type Decl, EMPTY_SYMBOL_TABLE, type LibraryRef, type Module, type SymbolTable } from "../schema.ts";
import { Reader, WireError } from "../wire.ts";
import { HIRLoadError, SUPPORTED_SCHEMA_VERSIONS } from "./common.ts";
import { decodeDecl } from "./declarations.ts";
import { mixedSchemas, pools, scanHeader } from "./pools.ts";
import { decodeSymbolTable } from "./symbols.ts";

// --------------------------------------------------------------------------- //
// raíz
// --------------------------------------------------------------------------- //

function decodeLibraryRef(r: Reader): LibraryRef {
  let alias = "";
  let phir = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: alias = r.readString(); break;
      case 18: phir = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { alias, phir };
}

function decodeModuleBody(r: Reader): Module {
  let schemaVersion = 0;
  let sourceFile = "";
  let symbols: SymbolTable | null = null;
  const items: Decl[] = [];
  const libraries: LibraryRef[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 8: schemaVersion = r.readUint32(); break;
      case 18: sourceFile = r.readString(); break;
      case 26: symbols = r.readMessage(decodeSymbolTable); break;
      case 34: items.push(r.readMessage(decodeDecl)); break;
      case 42: libraries.push(r.readMessage(decodeLibraryRef)); break;
      default: r.skip(tag);
    }
  }
  return {
    schemaVersion,
    sourceFile,
    symbols: symbols ?? EMPTY_SYMBOL_TABLE,
    items,
    libraries,
  };
}

/**
 * Bytes de un `.phir` -> {@link Module}, **sin** validar la versión del
 * esquema. Úsalo solo para inspeccionar un archivo del que se sospecha;
 * el camino normal es {@link loadModule}.
 *
 * @throws {HIRLoadError} si los bytes no son un `Module` protobuf.
 */
export function decodeModule(bytes: Uint8Array): Module {
  const anterior = pools.type;
  const anteriorV1 = pools.v1;
  try {
    const { version, pool } = scanHeader(bytes);
    pools.type = pool;
    pools.v1 = null;
    if (version === 1) {
      // esquema 1: los tipos van inline. Un pool aquí es un archivo que
      // mezcla los dos esquemas, no un v2 con otra etiqueta.
      if (pool.length !== 0) throw mixedSchemas("pool de tipos ('Module.types')");
      pools.v1 = { ids: new Map() };
    }
    return decodeModuleBody(new Reader(bytes));
  } catch (exc) {
    if (exc instanceof WireError) {
      throw new HIRLoadError(`no contiene un Module HIR válido: ${exc.message}`);
    }
    throw exc;
  } finally {
    pools.type = anterior;
    pools.v1 = anteriorV1;
  }
}

/**
 * Camino normal: decodifica **y** valida `schema_version` (fail-fast).
 *
 * Misma política que `loader.load_module`: un `.phir` de una versión que
 * este lector no conoce se rechaza con un mensaje accionable, jamás se
 * interpreta "a ver si cuela".
 *
 * @param bytes contenido del `.phir`.
 * @param origin nombre del archivo, solo para el mensaje de error.
 * @throws {HIRLoadError}
 */
export function loadModule(bytes: Uint8Array, origin = "<memoria>"): Module {
  let module: Module;
  try {
    module = decodeModule(bytes);
  } catch (exc) {
    if (exc instanceof HIRLoadError) {
      throw new HIRLoadError(`'${origin}' ${exc.message}`);
    }
    throw exc;
  }
  if (!SUPPORTED_SCHEMA_VERSIONS.has(module.schemaVersion)) {
    const supported = [...SUPPORTED_SCHEMA_VERSIONS].sort((a, b) => a - b).join(", ");
    throw new HIRLoadError(
      `schema_version ${module.schemaVersion} no soportada por el backend web ` +
        `(soportadas: ${supported}) en '${origin}'. Regenera el .phir con un ` +
        "frontend compatible o actualiza el backend.",
    );
  }
  return module;
}
