/**
 * La PASADA sobre un módulo: limpiar cuerpos y podar lo inalcanzable hasta
 * el punto fijo.
 */
import { Image } from "../../hir/link.ts";
import { type Decl, type FunctionDecl, type Module, type SymbolInfo, SymbolKind, type SymbolTable } from "../../hir/schema.ts";
import { cleanBody, cleanStmt } from "./cleaning.ts";
import { type Counters, DEFAULT_MAX_ROUNDS, type DceOptions, type DceResult, newCounters } from "./options.ts";
import { collectNames, declName, isAnchor } from "./reachability.ts";

// --------------------------------------------------------------------------- //
// pasada
// --------------------------------------------------------------------------- //

/**
 * Nombres que OTRAS unidades de la imagen referencian: las raíces de una
 * unidad de librería. Con esto, `IO.stdp` conserva `println` porque el
 * programa lo llama, y descarta `print` si nadie lo usa.
 *
 * Son NOMBRES, no símbolos resueltos: una llamada entre unidades es
 * `stdp.println`, y saber a qué unidad pertenece exige rehacer el binding
 * de imports que ya hizo la Semántica. Consecuencia asumida: si dos
 * unidades tienen una función con el mismo nombre (`__write__` está en
 * `IO.stdp` y en `IO.stdpf`), usar una conserva la otra. Sobra código, no
 * falta — que es el único lado por el que un DCE puede equivocarse.
 */
export function crossUnitRoots(image: Image, alias: string): readonly string[] {
  const names = new Set<string>();
  for (const unit of image.everyUnit) {
    if (unit.alias === alias) continue;
    for (const decl of unit.module.items) collectNames(decl, names);
  }
  return [...names];
}

/** ¿La unidad declara un `#export`? (entonces es una librería, no un programa). */
function isLibrary(module: Module): boolean {
  return module.items.some((d) => d.node.case === "export");
}

/**
 * Elimina el código muerto de un módulo.
 *
 * @returns el módulo nuevo y las estadísticas de lo eliminado.
 */
export function eliminateDeadCode(module: Module, options: DceOptions = {}): DceResult {
  const entry = options.entry ?? "main";
  const keepTests = options.keepTests ?? false;
  const keepHooks = options.keepHooks ?? true;
  const maxRounds = options.maxRounds ?? DEFAULT_MAX_ROUNDS;
  const counters = newCounters();

  // raíces fijas: la entrada, lo que pida el llamador y —en una librería sin
  // raíces explícitas— todas sus funciones (la visibilidad no viaja en v1).
  const fixedRoots = new Set<string>([entry, ...(options.roots ?? [])]);
  if (options.roots === undefined && isLibrary(module)) {
    for (const decl of module.items) {
      if (decl.node.case === "function") fixedRoots.add(decl.node.fn.name);
    }
  }
  // los hooks se despachan en runtime: sus cuerpos son raíces por sí mismos.
  if (keepHooks) {
    for (const entryHook of module.symbols.hooks) {
      if (entryHook.symbol !== null) fixedRoots.add(entryHook.symbol.name);
    }
    for (const cast of module.symbols.casts) fixedRoots.add(cast.name);
  }

  let current = module;
  let rounds = 0;
  for (; rounds < maxRounds; rounds++) {
    const cleaned = cleanBodies(current, counters, keepTests);
    const pruned = pruneUnreachable(cleaned, fixedRoots, keepTests, counters);
    if (pruned === current) break;
    current = pruned;
  }

  return {
    module: current,
    stats: {
      functions: counters.functions,
      structs: counters.structs,
      enums: counters.enums,
      tests: counters.tests,
      unreachableStatements: counters.unreachableStatements,
      pureStatements: counters.pureStatements,
      deadVars: counters.deadVars,
      symbols: counters.symbols,
      rounds,
      removed: counters.removed,
    },
  };
}

/** Fase intra-procedimiento: limpia cuerpos sin tocar la lista de items. */
function cleanBodies(module: Module, counters: Counters, keepTests: boolean): Module {
  let changed = false;
  const items: Decl[] = [];

  for (const decl of module.items) {
    switch (decl.node.case) {
      case "function": {
        const fn = decl.node.fn;
        if (fn.body === null) break;
        const body = cleanBody(fn.body, counters);
        if (body === fn.body) break;
        changed = true;
        const next: FunctionDecl = { ...fn, body };
        items.push({ ln: decl.ln, col: decl.col, node: { case: "function", fn: next } });
        continue;
      }
      case "test": {
        const test = decl.node.test;
        if (!keepTests) break;
        // el cuerpo y las dos cláusulas se limpian igual: son bloques.
        const limpia = (b: typeof test.body) =>
          b === null ? null : cleanBody(b, counters);
        const body = limpia(test.body);
        const errfinally = limpia(test.errfinally);
        const finallyBlock = limpia(test.finallyBlock);
        if (body === test.body && errfinally === test.errfinally &&
            finallyBlock === test.finallyBlock) break;
        changed = true;
        items.push({
          ln: decl.ln, col: decl.col,
          node: { case: "test", test: { ...test, body, errfinally, finallyBlock } },
        });
        continue;
      }
      case "statement": {
        // el nivel de módulo no tiene 'variables locales': solo se poda lo
        // inalcanzable y lo puro, con cuentas de uso vacías.
        const cleaned = cleanStmt(decl.node.stmt, {
          uses: { reads: new Map(), decls: new Map() },
          counters,
        });
        if (cleaned === decl.node.stmt) break;
        changed = true;
        // una sentencia de módulo que se elimina se va del árbol entera: si
        // dejáramos el 'Decl' con un nodo vacío, la contención lo leería como
        // HIR malformado (WEB901).
        if (cleaned !== null) {
          items.push({
            ln: decl.ln, col: decl.col,
            node: { case: "statement", stmt: cleaned },
          });
        }
        continue;
      }
      default:
        break;
    }
    items.push(decl);
  }
  return changed ? { ...module, items } : module;
}

/** Fase inter-procedimiento: alcanzabilidad desde las raíces. */
function pruneUnreachable(
  module: Module,
  fixedRoots: ReadonlySet<string>,
  keepTests: boolean,
  counters: Counters,
): Module {
  // índice nombre -> declaraciones (un nombre puede repetirse: overloads de
  // '__cast__' comparten nombre y no posición).
  const byName = new Map<string, Decl[]>();
  for (const decl of module.items) {
    const name = declName(decl);
    if (name === null) continue;
    const list = byName.get(name);
    if (list === undefined) byName.set(name, [decl]);
    else list.push(decl);
  }

  const live = new Set<Decl>();
  const worklist: string[] = [...fixedRoots];

  // toda declaración ancla (directivas, sentencias de módulo, #extern) está
  // viva y aporta sus referencias.
  for (const decl of module.items) {
    if (isAnchor(decl) || (keepTests && decl.node.case === "test")) {
      live.add(decl);
      const names = new Set<string>();
      collectNames(decl, names);
      worklist.push(...names);
    }
  }

  const visited = new Set<string>();
  while (worklist.length > 0) {
    const name = worklist.pop()!;
    if (visited.has(name)) continue;
    visited.add(name);
    for (const decl of byName.get(name) ?? []) {
      if (live.has(decl)) continue;
      live.add(decl);
      const names = new Set<string>();
      collectNames(decl, names);
      for (const next of names) if (!visited.has(next)) worklist.push(next);
    }
  }

  const items = module.items.filter((decl) => {
    if (live.has(decl)) return true;
    switch (decl.node.case) {
      case "function": counters.functions++; break;
      case "struct": counters.structs++; break;
      case "enum": counters.enums++; break;
      case "test": counters.tests++; break;
      default: break;
    }
    const name = declName(decl) ?? (decl.node.case === "test" ? decl.node.test.name : "?");
    counters.removed.push(name);
    return false;
  });

  if (items.length === module.items.length) return module;

  const keptFunctions = new Set<string>();
  const keptTypes = new Set<string>();
  const keptBodies = new Set<string>();
  for (const decl of items) {
    switch (decl.node.case) {
      case "function":
        keptFunctions.add(decl.node.fn.name);
        keptBodies.add(`${decl.node.fn.name}#${decl.ln}`);
        break;
      case "struct": keptTypes.add(decl.node.struct.name); break;
      case "enum": keptTypes.add(decl.node.enumDecl.name); break;
      default: break;
    }
  }

  return {
    ...module,
    items,
    symbols: pruneSymbols(module.symbols, keptFunctions, keptTypes, keptBodies, counters),
  };
}

/**
 * La tabla de símbolos acompaña al árbol: dejar el símbolo de una función
 * borrada haría que el codegen (o un `--emit-hir` posterior) creyera que
 * existe. Solo se retiran los símbolos cuya DECLARACIÓN se eliminó; los
 * imports, variables globales y demás se conservan tal cual.
 */
function pruneSymbols(
  table: SymbolTable,
  keptFunctions: ReadonlySet<string>,
  keptTypes: ReadonlySet<string>,
  keptBodies: ReadonlySet<string>,
  counters: Counters,
): SymbolTable {
  const values = new Map<string, SymbolInfo>();
  for (const [name, sym] of table.values) {
    if (sym.kind === SymbolKind.FUNCTION && !keptFunctions.has(name)) {
      counters.symbols++;
      continue;
    }
    values.set(name, sym);
  }
  const types = new Map<string, SymbolInfo>();
  for (const [name, sym] of table.types) {
    if (
      (sym.kind === SymbolKind.STRUCT || sym.kind === SymbolKind.ENUM) &&
      !keptTypes.has(name)
    ) {
      counters.symbols++;
      continue;
    }
    types.set(name, sym);
  }
  const hooks = table.hooks.filter(
    (h) => h.symbol === null || keptBodies.has(`${h.symbol.name}#${h.symbol.ln}`),
  );
  const casts = table.casts.filter((s) => keptBodies.has(`${s.name}#${s.ln}`));
  counters.symbols += (table.hooks.length - hooks.length) + (table.casts.length - casts.length);
  return { types, values, hooks, casts };
}
