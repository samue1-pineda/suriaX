// Lowering HIR -> WIR: resuelve nombres, tipos y llamadas a `IO`; lo que no cabe da `WEB1xx`.

import { Severity, WebCode, DiagnosticBag, type Diagnostic } from "../diagnostics.ts";
import {
  TypeKind,
  type Block,
  type CaseArm,
  type Expr,
  type FunctionDecl,
  type IfStmt,
  type Module,
  type Stmt,
  type Type,
} from "../hir/schema.ts";
import type { Image } from "../hir/link.ts";
import { encodeUtf8 } from "../hir/write.ts";
import {
  WirBinOp,
  WirType,
  WirUnOp,
  isComparison,
  type WirExpr,
  type WirFunc,
  type WirGlobal,
  type WirHostImport,
  type WirLocal,
  type WirModule,
  type WirStmt,
  type WirString,
} from "./wir.ts";

/** Nombre de la función sintética que agrupa las sentencias de módulo. */
export const MODULE_INIT = "__module_init";

/**
 * Primitivas que aporta el host. Las que escriben un valor lo formatean en el
 * host, no en WASM; se declaran solo las que el programa usa.
 */
const HOST_IMPORTS: readonly WirHostImport[] = [
  { module: "env", name: "__write__", params: [WirType.I32, WirType.I32], result: WirType.VOID },
  { module: "env", name: "__write_int__", params: [WirType.I64], result: WirType.VOID },
  { module: "env", name: "__write_float__", params: [WirType.F64], result: WirType.VOID },
  { module: "env", name: "__write_bool__", params: [WirType.I32], result: WirType.VOID },
  { module: "env", name: "__write_char__", params: [WirType.I32], result: WirType.VOID },
  // Por ÍNDICE en la tabla de constantes, no (puntero, longitud): una
  // variable 'str' guarda un solo número.
  { module: "env", name: "__write_str__", params: [WirType.I32], result: WirType.VOID },
];

/** Identidad de cada primitiva en {@link HOST_IMPORTS}. */
export const Host = {
  WRITE: 0,
  WRITE_INT: 1,
  WRITE_FLOAT: 2,
  WRITE_BOOL: 3,
  WRITE_CHAR: 4,
  WRITE_STR: 5,
} as const;

/**
 * Funciones de la librería `IO` y su traducción. `newline` indica si tras
 * escribir el argumento hay que escribir un salto de línea — es toda la
 * diferencia entre `print` y `println` en `stdlib/io/stdp.libsrx`.
 */
export const IO_INTRINSICS: ReadonlyMap<string, { readonly newline: boolean }> = new Map([
  ["print", { newline: false }],
  ["println", { newline: true }],
  ["printf", { newline: false }],
]);

/** Un trozo de lo que se imprime: texto constante o un valor ya bajado. */
type PrintItem = { readonly text: string } | { readonly write: WirExpr };

export interface LowerResult {
  /** Módulo WIR listo para los backends, o `null` si hubo diagnósticos. */
  readonly module: WirModule | null;
  readonly diagnostics: readonly Diagnostic[];
}

const BINARY_OPS: ReadonlyMap<string, WirBinOp> = new Map([
  ["+", WirBinOp.ADD], ["-", WirBinOp.SUB], ["*", WirBinOp.MUL],
  ["/", WirBinOp.DIV], ["%", WirBinOp.REM],
  ["==", WirBinOp.EQ], ["!=", WirBinOp.NE],
  ["<", WirBinOp.LT], ["<=", WirBinOp.LE],
  [">", WirBinOp.GT], [">=", WirBinOp.GE],
  // 'and'/'or' no están: cortocircuitan, y bajan a WirExpr.logical.
]);

/**
 * Baja una imagen ya contenida y optimizada: la unidad principal y sus
 * librerías. Las unidades para las que `trusted` es verdadero las aporta el
 * host y no se traducen.
 */
export function lowerImage(image: Image,
                           trusted: (alias: string) => boolean = () => false)
    : LowerResult {
  // Librerías primero y el main al final: el mismo orden en que el intérprete
  // ejecuta el nivel de módulo.
  const units = [...image.units.values(), image.main]
    .filter((unit) => !trusted(unit.alias));
  return new Lowering(units, image.main.alias).run();
}

/** Baja un módulo HIR suelto al WIR (una sola unidad, sin librerías). */
export function lowerModule(module: Module): LowerResult {
  return new Lowering([{ alias: "", module } as LowerUnit], "").run();
}

/** Lo que el lowering necesita de una unidad: su alias y su HIR. */
interface LowerUnit {
  readonly alias: string;
  readonly module: Module;
}

/**
 * Cómo un nombre local de una unidad llega a otra unidad o a una función: la
 * resolución que la Semántica dejó en el HIR, leída tal cual.
 */
interface Bindings {
  /** nombre local -> alias de la unidad que nombra (`basic` -> `math.basic`). */
  readonly modules: Map<string, string>;
  /** nombre local -> función concreta de otra unidad (`#from m #import f`). */
  readonly functions: Map<string, { unit: string; name: string }>;
}

/** Alcance léxico: nombre -> índice de local. Se apila por bloque. */
interface Scope {
  readonly names: Map<string, number>;
  readonly parent: Scope | null;
}

function lookup(scope: Scope | null, name: string): number | null {
  for (let s = scope; s !== null; s = s.parent) {
    const index = s.names.get(name);
    if (index !== undefined) return index;
  }
  return null;
}

class Lowering {
  readonly #units: readonly LowerUnit[];
  readonly #mainAlias: string;
  /** alias de unidad -> cómo resuelve sus nombres importados. */
  readonly #bindings = new Map<string, Bindings>();
  /** alias de unidad -> sus funciones con cuerpo, por nombre. */
  readonly #byUnit = new Map<string, Map<string, FunctionDecl>>();
  /** unidad cuyo cuerpo se está bajando: decide contra qué se resuelve un nombre. */
  #unit = "";
  readonly #bag: DiagnosticBag;
  /** clave `unidad::función` -> índice en `funcs`. */
  readonly #funcIndex = new Map<string, number>();
  /** Firmas, para tipar las llamadas sin volver a mirar el HIR. */
  readonly #signatures: { params: WirType[]; result: WirType }[] = [];
  /** primitiva canónica -> su índice en `#hostImports` (orden de primer uso). */
  readonly #hostUsed = new Map<number, number>();
  readonly #hostImports: WirHostImport[] = [];
  /** `Enum.ITEM` -> su entero, por nombre de enum (solo enums sin payload). */
  readonly #enums = new Map<string, Map<string, bigint>>();
  /** clave `unidad::nombre` -> índice en `#globals`. */
  readonly #globalIndex = new Map<string, number>();
  readonly #globals: WirGlobal[] = [];
  readonly #strings: WirString[] = [];
  readonly #stringByText = new Map<string, number>();
  #dataSize = 0;

  // --- estado de la función que se está bajando ---
  /** Parámetros primero y variables después, en un solo espacio de índices, como WASM. */
  #frame: WirLocal[] = [];
  #paramCount = 0;
  #scope: Scope | null = null;
  #result: WirType = WirType.VOID;
  /** Bucles abiertos: 'break'/'continue' sin bucle no tienen a dónde saltar. */
  #loopDepth = 0;

  constructor(units: readonly LowerUnit[], mainAlias: string) {
    this.#units = units;
    this.#mainAlias = mainAlias;
    const main = units.find((u) => u.alias === mainAlias) ?? units[units.length - 1];
    this.#bag = new DiagnosticBag(main?.module.sourceFile || "<módulo>");
  }

  /** Índice de import de una primitiva del host, reservándolo al primer uso. */
  #hostIndex(primitive: number): number {
    const existing = this.#hostUsed.get(primitive);
    if (existing !== undefined) return existing;
    const index = this.#hostImports.length;
    this.#hostUsed.set(primitive, index);
    this.#hostImports.push(HOST_IMPORTS[primitive]!);
    return index;
  }

  #key(unit: string, name: string): string {
    return `${unit}::${name}`;
  }

  /**
   * Lee del HIR cómo cada unidad ligó los nombres que importó; espejo de
   * `interpreter._run_module_level`.
   */
  #collectBindings(): void {
    const known = new Set(this.#units.map((u) => u.alias));
    for (const unit of this.#units) {
      const modules = new Map<string, string>();
      const functions = new Map<string, { unit: string; name: string }>();
      for (const decl of unit.module.items) {
        if (decl.node.case === "import") {
          const d = decl.node.directive;
          const local = d.binding || d.alias || d.lib;
          if (local !== "") modules.set(local, d.unit || d.lib);
        } else if (decl.node.case === "from") {
          const d = decl.node.directive;
          const from = d.unit || d.lib;
          const local = d.alias || d.name;
          if (local === "") continue;
          const submodule = `${from}.${d.name}`;
          if (known.has(submodule)) modules.set(local, submodule);
          else functions.set(local, { unit: from, name: d.name });
        }
      }
      this.#bindings.set(unit.alias, { modules, functions });
    }
  }

  /**
   * Los enums de todas las unidades, con el entero de cada item: el explícito
   * o, si no hay, el siguiente al anterior empezando en cero.
   */
  #collectEnums(): void {
    for (const unit of this.#units) {
      for (const decl of unit.module.items) {
        if (decl.node.case !== "enum") continue;
        const items = new Map<string, bigint>();
        let siguiente = 0n;
        for (const item of decl.node.enumDecl.items) {
          if (item.payloadTypeIds.length > 0) {
            this.#unsupported(
              `el item '${decl.node.enumDecl.name}.${item.name}' lleva datos ` +
                "(el enum es un tipo suma, no un entero)",
              decl,
            );
            continue;
          }
          if (item.value !== null) {
            const literal = item.value.node;
            if (literal.case !== "literal" || literal.literal.kind !== "int") {
              this.#unsupported(
                `el valor de '${decl.node.enumDecl.name}.${item.name}' no es ` +
                  "un literal entero",
                decl,
              );
              continue;
            }
            siguiente = literal.literal.value;
          }
          items.set(item.name, siguiente);
          siguiente += 1n;
        }
        this.#enums.set(decl.node.enumDecl.name, items);
      }
    }
  }

  /**
   * Las variables de nivel de módulo -> globales del WIR. Si el valor inicial
   * no es una constante, la global arranca a cero y `__module_init` se lo asigna.
   */
  #collectGlobals(): void {
    for (const unit of this.#units) {
      this.#unit = unit.alias;
      for (const decl of unit.module.items) {
        if (decl.node.case !== "statement") continue;
        const stmt = decl.node.stmt.node;
        if (stmt.case !== "varDecl") continue;
        const type = this.#valueType(stmt.type, `la global '${stmt.name}'`, decl);
        const constante = this.#constanteDe(stmt.value, type, stmt.type);
        this.#globalIndex.set(this.#key(unit.alias, stmt.name),
                              this.#globals.length);
        this.#globals.push({
          name: this.#wirName(unit.alias, stmt.name),
          type,
          // mutable si el programa la reasigna O si su valor hay que
          // calcularlo: sin eso, el 'global.set' del init no validaría.
          mutable: stmt.qualifier !== "const" || constante === null,
          init: constante ?? (type === WirType.F64 ? 0 : 0n),
        });
      }
    }
    this.#unit = "";
  }

  /** El valor de `expr` si es una CONSTANTE que WASM admite como init. */
  #constanteDe(expr: Expr | null, tipo: WirType,
               declarado: Type | null): bigint | number | null {
    if (expr === null) return null;
    if (expr.node.case !== "literal") return null;
    const literal = expr.node.literal;
    if (literal.kind === "int") {
      return tipo === WirType.F64 ? Number(literal.value) : literal.value;
    }
    if (literal.kind === "float") return literal.value;
    if (literal.kind === "bool") return literal.value ? 1n : 0n;
    if (literal.kind === "char") {
      return BigInt(String(literal.value).codePointAt(0) ?? 0);
    }
    if (literal.kind === "str" && declarado?.kind === TypeKind.STR) {
      // una cadena es el ÍNDICE de su constante: eso sí es un entero
      return BigInt(this.#intern(String(literal.value)));
    }
    return null;
  }

  run(): LowerResult {
    this.#collectBindings();
    this.#collectEnums();
    this.#collectGlobals();

    // 1) índice de funciones de TODAS las unidades antes de bajar ningún
    //    cuerpo: una función puede llamar a otra declarada más abajo.
    const declared: { unit: string; fn: FunctionDecl }[] = [];
    for (const unit of this.#units) {
      const funcs = new Map<string, FunctionDecl>();
      this.#byUnit.set(unit.alias, funcs);
      for (const decl of unit.module.items) {
        if (decl.node.case !== "function") continue;
        const fn = decl.node.fn;
        if (fn.body === null) continue;  // prototipo: lo aporta el host
        if (fn.dunder !== "") {
          this.#unsupported(`la función '${fn.name}' es un hook/dunder`, decl);
          continue;
        }
        funcs.set(fn.name, fn);
        this.#funcIndex.set(this.#key(unit.alias, fn.name), declared.length);
        declared.push({ unit: unit.alias, fn });
        this.#unit = unit.alias;
        this.#signatures.push({
          params: fn.params.map((p) => this.#valueType(p.type, `el parámetro '${p.name}'`, decl)),
          result: this.#valueType(fn.returnType, `el retorno de '${fn.name}'`, decl, true),
        });
      }
    }

    // 2) sentencias de nivel de módulo -> un `__module_init`, en el orden del
    //    intérprete. Su índice se reserva antes, por si alguna llama a una función.
    const withStmts = this.#units
      .map((unit) => ({
        unit,
        stmts: unit.module.items.filter((d) => d.node.case === "statement"),
      }))
      .filter((entry) => entry.stmts.length > 0);
    let initIndex: number | null = null;
    if (withStmts.length > 0) {
      initIndex = declared.length;
      this.#funcIndex.set(this.#key(this.#mainAlias, MODULE_INIT), initIndex);
      this.#signatures.push({ params: [], result: WirType.VOID });
    }

    // 3) cuerpos
    const funcs: WirFunc[] = [];
    for (let i = 0; i < declared.length; i++) {
      const entry = declared[i]!;
      this.#unit = entry.unit;
      funcs.push(this.#lowerFunction(entry.fn, this.#signatures[i]!,
                                     entry.unit));
    }
    if (initIndex !== null) {
      this.#frame = [];
      this.#paramCount = 0;
      this.#scope = { names: new Map(), parent: null };
      this.#result = WirType.VOID;
      this.#loopDepth = 0;
      const body: WirStmt[] = [];
      for (const { unit, stmts } of withStmts) {
        this.#unit = unit.alias;
        for (const decl of stmts) {
          if (decl.node.case !== "statement") continue;
          const stmt = decl.node.stmt.node;
          const global = stmt.case === "varDecl"
            ? this.#globalIndex.get(this.#key(unit.alias, stmt.name))
            : undefined;
          if (global !== undefined) {
            // ya está declarada como global; aquí solo se le da su valor, y
            // solo si no cabía como constante de inicialización.
            const entrada = this.#globals[global]!;
            if (stmt.case === "varDecl" && stmt.value !== null &&
                this.#constanteDe(stmt.value, entrada.type, stmt.type) === null) {
              body.push({
                kind: "global.set", pos: decl.node.stmt, index: global,
                value: this.#lowerExpr(stmt.value, entrada.type),
              });
            }
            continue;
          }
          this.#lowerStmt(decl.node.stmt, body);
        }
      }
      funcs.push({
        name: MODULE_INIT, params: [], locals: this.#frame,
        result: WirType.VOID, body, exported: true,
      });
    }

    const diagnostics = this.#bag.items;
    if (diagnostics.some((d) => d.severity === Severity.CRITICAL)) {
      return { module: null, diagnostics };
    }
    // la entrada es SIEMPRE la de la unidad principal: una librería puede
    // traer su propia 'main' sin que eso cambie qué programa se ejecuta.
    const entry = this.#funcIndex.get(this.#key(this.#mainAlias, "main"));
    return {
      module: {
        source: this.#units.find((u) => u.alias === this.#mainAlias)
                    ?.module.sourceFile ?? "",
        imports: this.#hostImports,
        funcs,
        strings: this.#strings,
        globals: this.#globals,
        dataSize: this.#dataSize,
        entry: entry === undefined ? null : entry,
        init: initIndex,
      },
      diagnostics,
    };
  }

  // ------------------------------------------------------------------ //
  // diagnósticos
  // ------------------------------------------------------------------ //

  #unsupported(what: string, pos: { ln: number; col: number }): void {
    this.#bag.add(
      WebCode.CODEGEN_UNSUPPORTED,
      `${what}: el codegen del target web v2 traduce variables (locales y de ` +
        "módulo), aritmética, comparaciones, llamadas, control de flujo, " +
        "'match', 'cast' entre numéricos, enums sin payload y cadenas " +
        "constantes",
      pos,
    );
  }

  #badType(what: string, type: Type | null, pos: { ln: number; col: number }): void {
    const shown = type === null ? "desconocido" : `'${describeType(type)}'`;
    this.#bag.add(
      WebCode.CODEGEN_TYPE,
      `${what} es de tipo ${shown}, que el codegen del target web v2 no ` +
        "representa (int, float, bool, char, void, 'str' constante y los " +
        "'enum' sin payload sí; un struct o un puntero, no)",
      pos,
    );
  }

  // ------------------------------------------------------------------ //
  // tipos
  // ------------------------------------------------------------------ //

  #valueType(
    type: Type | null,
    what: string,
    pos: { ln: number; col: number },
    allowVoid = false,
  ): WirType {
    if (type === null) {
      this.#badType(what, type, pos);
      return WirType.I64;
    }
    switch (type.kind) {
      case TypeKind.INT: return WirType.I64;
      case TypeKind.FLOAT: return WirType.F64;
      case TypeKind.BOOL: return WirType.I32;
      case TypeKind.CHAR: return WirType.I32;
      case TypeKind.VOID:
        if (allowVoid) return WirType.VOID;
        this.#badType(what, type, pos);
        return WirType.I64;
      case TypeKind.STR: return WirType.I32;
      case TypeKind.NOMINAL:
        // Un enum SIN payload es un entero con nombre: cabe en el WIR tal
        // cual. Cualquier otro nominal (un struct) no, y por eso se pregunta
        // por la tabla en vez de aceptar todo lo nominal.
        if (this.#enums.has(type.name)) return WirType.I64;
        this.#badType(what, type, pos);
        return WirType.I64;
      default:
        this.#badType(what, type, pos);
        return WirType.I64;
    }
  }

  // ------------------------------------------------------------------ //
  // funciones
  // ------------------------------------------------------------------ //

  /**
   * Nombre de la función en el WIR. Las de una librería van cualificadas
   * (`math.basic.add`): el nombre acaba siendo un export de WASM y no puede
   * repetirse.
   */
  #wirName(unit: string, name: string): string {
    return unit === this.#mainAlias ? name : `${unit}.${name}`;
  }

  #lowerFunction(fn: FunctionDecl, signature: { params: WirType[]; result: WirType },
                 unit: string): WirFunc {
    const params: WirLocal[] = fn.params.map((p, i) => ({
      name: p.name,
      type: signature.params[i] ?? WirType.I64,
    }));
    this.#frame = [...params];
    this.#paramCount = params.length;
    this.#result = signature.result;
    this.#loopDepth = 0;
    const names = new Map<string, number>();
    params.forEach((p, i) => names.set(p.name, i));
    this.#scope = { names, parent: null };

    const body: WirStmt[] = [];
    if (fn.body !== null) this.#lowerBlock(fn.body, body);

    return {
      name: this.#wirName(unit, fn.name),
      params,
      // solo los declarados: los parámetros ya viajan aparte y WASM los
      // numera antes que ellos.
      locals: this.#frame.slice(this.#paramCount),
      result: signature.result,
      body,
      exported: true,
    };
  }

  #lowerBlock(block: Block, out: WirStmt[]): void {
    const saved = this.#scope;
    this.#scope = { names: new Map(), parent: saved };
    for (const stmt of block.statements) this.#lowerStmt(stmt, out);
    this.#scope = saved;
  }

  /**
   * Declara un local NUEVO aunque el nombre ya exista: WASM no tiene scopes,
   * así que el sombreado se resuelve aquí.
   */
  #declareLocal(name: string, type: WirType): number {
    const index = this.#frame.length;
    this.#frame.push({ name, type });
    this.#scope?.names.set(name, index);
    return index;
  }

  // ------------------------------------------------------------------ //
  // sentencias
  // ------------------------------------------------------------------ //

  #lowerStmt(stmt: Stmt, out: WirStmt[]): void {
    const node = stmt.node;
    switch (node.case) {
      case "varDecl": {
        const type = this.#valueType(node.type, `la variable '${node.name}'`, stmt);
        // El inicializador se baja ANTES de declarar el local: 'var int x = x'
        // debe resolver la 'x' de fuera, no la que se está declarando.
        const value = node.value === null
          // Una cadena es un ÍNDICE, y el índice 0 es la primera constante
          // del programa, no la vacía: 'var str s;' se inicializa internando
          // "" en vez de heredar el texto que otro escribió antes.
          ? (node.type?.kind === TypeKind.STR
              ? { kind: "const", type: WirType.I32,
                  value: BigInt(this.#intern("")) } as WirExpr
              : zeroOf(type))
          : this.#lowerExpr(node.value, type);
        const index = this.#declareLocal(node.name, type);
        // Sin inicializador se emite el cero explícito: un 'var' dentro de un
        // bucle conservaría si no el valor de la iteración anterior.
        out.push({ kind: "local.set", pos: stmt, index, value });
        return;
      }

      case "expr": {
        const expr = node.expr;
        // 'x = 1;' llega como ExprStmt(Assignment): es una asignación, no un
        // valor que se descarta.
        if (expr.node.case === "assignment") {
          const target = expr.node.target;
          if (target.node.case !== "identifier") {
            this.#unsupported("asignar a algo que no es una variable", expr);
            return;
          }
          const index = lookup(this.#scope, target.node.name);
          if (index === null) {
            const global = this.#globalIndex.get(
              this.#key(this.#unit, target.node.name));
            if (global === undefined) {
              this.#unsupported(
                `la variable '${target.node.name}' no está en alcance`, expr);
              return;
            }
            out.push({
              kind: "global.set", pos: stmt, index: global,
              value: this.#lowerExpr(expr.node.value, this.#globals[global]!.type),
            });
            return;
          }
          const type = this.#typeOfLocal(index);
          out.push({
            kind: "local.set", pos: stmt, index,
            value: this.#lowerExpr(expr.node.value, type),
          });
          return;
        }
        const value = this.#lowerExpr(expr, null);
        out.push({ kind: "drop", pos: stmt, value });
        return;
      }

      case "return":
        out.push({
          kind: "return", pos: stmt,
          value: node.value === null ? null : this.#lowerExpr(node.value, this.#result),
        });
        return;

      case "block":
        this.#lowerBlock(node.block, out);
        return;

      case "if":
        out.push(this.#lowerIf(node.ifStmt, stmt));
        return;

      case "while": {
        const condition = this.#condition(node.condition, "la condición del 'while'");
        const body: WirStmt[] = [];
        this.#loopDepth++;
        this.#lowerBlock(node.body, body);
        this.#loopDepth--;
        out.push({ kind: "while", pos: stmt, condition, body });
        return;
      }

      case "match": {
        out.push(...this.#lowerMatch(node.subject, node.cases, stmt));
        return;
      }

      case "break":
      case "continue":
        if (this.#loopDepth === 0) {
          // la Semántica ya lo rechaza; sin bucle no hay etiqueta a la que
          // saltar y el binario saldría mal formado.
          this.#unsupported(`'${node.case}' fuera de un bucle`, stmt);
          return;
        }
        out.push({ kind: node.case, pos: stmt });
        return;

      case "none":
        this.#bag.add(
          WebCode.MALFORMED_NODE,
          "una sentencia llegó sin variante en el HIR", stmt,
        );
        return;

      default:
        this.#unsupported(`la sentencia '${node.case}'`, stmt);
        return;
    }
  }

  /** El entero de `Enum.ITEM`, o `null` si `obj` no es el nombre de un enum. */
  #enumMember(obj: Expr, member: string): bigint | null {
    if (obj.node.case !== "identifier") return null;
    const items = this.#enums.get(obj.node.name);
    if (items === undefined) return null;
    return items.get(member) ?? null;
  }

  /**
   * `match` -> el sujeto en un local y una cadena de `if / else if`.
   *
   * El sujeto se evalúa una vez y se guarda en `match$N` (no escribible en
   * suriaX). No se añade caso por defecto: la exhaustividad es de la
   * Semántica (SEM030).
   */
  #lowerMatch(subject: Expr, cases: readonly CaseArm[],
              pos: { ln: number; col: number }): WirStmt[] {
    const tipo = this.#valueType(subject.restype, "el sujeto del 'match'", pos);
    if (tipo === WirType.F64) {
      // comparar floats por igualdad es una trampa, y ningún 'match' del
      // lenguaje lo necesita: los sujetos son enteros, chars, bools o enums.
      this.#unsupported("un 'match' sobre un 'float'", pos);
      return [];
    }
    const index = this.#declareLocal(`match$${this.#frame.length}`, tipo);
    const salida: WirStmt[] = [
      { kind: "local.set", pos, index, value: this.#lowerExpr(subject, tipo) },
    ];

    // se construye de ATRÁS hacia adelante: cada caso envuelve al siguiente
    // en su rama 'else', que es la forma que tiene el WIR de encadenarlos.
    let resto: WirStmt[] = [];
    for (let i = cases.length - 1; i >= 0; i--) {
      const arm = cases[i]!;
      const cuerpo: WirStmt[] = [];
      this.#lowerStmt(arm.body, cuerpo);
      const condicion: WirExpr = {
        kind: "binary",
        type: WirType.I32,
        op: WirBinOp.EQ,
        operandType: tipo,
        left: { kind: "local.get", type: tipo, index },
        right: this.#lowerExpr(arm.pattern, tipo),
      };
      resto = [{
        kind: "if", pos: arm.pattern, condition: condicion,
        then: cuerpo, otherwise: resto,
      }];
    }
    salida.push(...resto);
    return salida;
  }

  /** Tipo del local `index` (parámetros y variables, mismo espacio). */
  #typeOfLocal(index: number): WirType {
    return this.#frame[index]?.type ?? WirType.I64;
  }

  /**
   * Condición de un `if`/`while`. Tiene que ser i32 o el binario no valida;
   * la Semántica ya exige `bool`, esto es defensa en profundidad.
   */
  #condition(expr: Expr, what: string): WirExpr {
    const lowered = this.#lowerExpr(expr, WirType.I32);
    if (lowered.type !== WirType.I32) {
      this.#badType(what, expr.restype, expr);
    }
    return lowered;
  }

  #lowerIf(node: IfStmt, at: Stmt): WirStmt {
    const condition = this.#condition(node.condition, "la condición del 'if'");
    const then: WirStmt[] = [];
    this.#lowerBlock(node.thenBlock, then);

    const otherwise: WirStmt[] = [];
    switch (node.elseBranch.case) {
      case "block":
        this.#lowerBlock(node.elseBranch.block, otherwise);
        break;
      case "if":
        otherwise.push(this.#lowerIf(node.elseBranch.ifStmt, at));
        break;
      case "none":
        break;
    }
    return { kind: "if", pos: at, condition, then, otherwise };
  }

  // ------------------------------------------------------------------ //
  // expresiones
  // ------------------------------------------------------------------ //

  /**
   * @param expected tipo que el contexto espera (`null` = el que salga). No
   *   se COERCIONA nada —suriaX no tiene coerciones implícitas—: sirve para
   *   tipar los literales enteros que también valen como `float`.
   */
  #lowerExpr(expr: Expr, expected: WirType | null): WirExpr {
    const node = expr.node;
    switch (node.case) {
      case "literal": {
        const literal = node.literal;
        switch (literal.kind) {
          case "int":
            return expected === WirType.F64
              ? { kind: "const", type: WirType.F64, value: Number(literal.value) }
              : { kind: "const", type: WirType.I64, value: literal.value };
          case "float":
            return { kind: "const", type: WirType.F64, value: literal.value };
          case "bool":
            return { kind: "const", type: WirType.I32, value: literal.value ? 1n : 0n };
          case "char": {
            // el code point, no la unidad UTF-16: 'codePointAt' respeta los
            // pares suplentes y un char de suriaX es siempre uno solo.
            const text = String(literal.value);
            return {
              kind: "const", type: WirType.I32,
              value: BigInt(text.codePointAt(0) ?? 0),
            };
          }
          case "str":
            // el índice de la constante, no su texto: ver `#valueType`.
            return {
              kind: "const", type: WirType.I32,
              value: BigInt(this.#intern(String(literal.value))),
            };
          default:
            this.#unsupported(`el literal '${literal.kind}'`, expr);
            return { kind: "const", type: WirType.I64, value: 0n };
        }
      }

      case "identifier": {
        const index = lookup(this.#scope, node.name);
        if (index !== null) {
          return { kind: "local.get", type: this.#typeOfLocal(index), index };
        }
        const global = this.#globalIndex.get(this.#key(this.#unit, node.name));
        if (global !== undefined) {
          return {
            kind: "global.get", type: this.#globals[global]!.type, index: global,
          };
        }
        this.#unsupported(`'${node.name}' no es una variable en alcance`, expr);
        return { kind: "const", type: WirType.I64, value: 0n };
      }

      case "binary": {
        // 'and'/'or' NO son binarios: cortocircuitan (ver WirExpr.logical).
        if (node.op === "and" || node.op === "or") {
          return {
            kind: "logical",
            type: WirType.I32,
            op: node.op,
            left: this.#condition(node.left, `el lado izquierdo de '${node.op}'`),
            right: this.#condition(node.right, `el lado derecho de '${node.op}'`),
          };
        }
        const op = BINARY_OPS.get(node.op);
        if (op === undefined) {
          this.#unsupported(`el operador '${node.op}'`, expr);
          return { kind: "const", type: WirType.I64, value: 0n };
        }
        // Sobre cadenas solo valen '=='/'!=': una cadena es el índice de una
        // constante internada por texto, así que la igualdad es correcta pero
        // el orden no (los índices van por aparición), y '+' necesita memoria
        // dinámica.
        if (node.left.restype?.kind === TypeKind.STR ||
            node.right.restype?.kind === TypeKind.STR) {
          if (op !== WirBinOp.EQ && op !== WirBinOp.NE) {
            this.#bag.add(
              WebCode.CODEGEN_STRING,
              `el operador '${node.op}' sobre cadenas: el target web v1 ` +
                "representa cada cadena por su índice de constante, con el " +
                "que solo '=='/'!=' contestan bien; concatenar y comparar " +
                "por orden necesitan el runtime de cadenas, que aún no existe",
              expr,
            );
            return { kind: "const", type: WirType.I32, value: 0n };
          }
        }
        // el tipo de los OPERANDOS manda: en 'a < b' el resultado es bool
        // pero la instrucción depende de si a y b son i64 o f64.
        const operandType = this.#operandType(node.left, node.right, expr);
        const left = this.#lowerExpr(node.left, operandType);
        const right = this.#lowerExpr(node.right, operandType);
        return {
          kind: "binary",
          type: isComparison(op) ? WirType.I32 : operandType,
          op, operandType, left, right,
        };
      }

      case "unary": {
        if (node.op === "not" || node.op === "!") {
          return {
            kind: "unary", type: WirType.I32, op: WirUnOp.NOT,
            operand: this.#lowerExpr(node.operand, WirType.I32),
          };
        }
        if (node.op === "-") {
          const operand = this.#lowerExpr(node.operand, expected);
          return { kind: "unary", type: operand.type, op: WirUnOp.NEG, operand };
        }
        this.#unsupported(`el operador unario '${node.op}'`, expr);
        return { kind: "const", type: WirType.I64, value: 0n };
      }

      case "call":
        return this.#lowerCall(expr, node.callee, node.args);

      case "assignment":
        this.#unsupported("una asignación usada como valor", expr);
        return { kind: "const", type: WirType.I64, value: 0n };

      case "member": {
        // 'Color.VERDE': el único acceso a miembro que se traduce; el item de
        // un enum sin payload es una constante.
        const valor = this.#enumMember(node.obj, node.member);
        if (valor !== null) {
          return { kind: "const", type: WirType.I64, value: valor };
        }
        this.#unsupported(`el acceso al miembro '${node.member}'`, expr);
        return { kind: "const", type: WirType.I64, value: 0n };
      }

      case "cast": {
        const destino = this.#valueType(node.type, "el destino del 'cast'", expr);
        const origen = this.#valueType(
          node.value.restype, "el valor del 'cast'", expr);
        if (node.hook !== null) {
          // un '__cast__' declarado por el usuario es una LLAMADA, no un
          // cambio de representación: el web todavía no la resuelve.
          this.#unsupported(
            "un 'cast' que invoca un '__cast__' declarado", expr);
          return { kind: "const", type: destino, value: 0n };
        }
        if (node.type?.kind === TypeKind.STR ||
            node.value.restype?.kind === TypeKind.STR) {
          // 'cast<str>(7)' fabrica una cadena, y sin runtime de cadenas no hay
          // dónde ponerla.
          this.#bag.add(
            WebCode.CODEGEN_STRING,
            "un 'cast' de o hacia 'str': el target web v1 solo maneja " +
              "cadenas CONSTANTES (las que están escritas en el programa); " +
              "fabricar una necesita el runtime de cadenas, que aún no existe",
            expr,
          );
          return { kind: "const", type: destino, value: 0n };
        }
        const value = this.#lowerExpr(node.value, origen);
        if (origen === destino) return value;
        return { kind: "convert", type: destino, from: origen, value };
      }

      case "none":
        this.#bag.add(WebCode.MALFORMED_NODE, "una expresión llegó sin variante", expr);
        return { kind: "const", type: WirType.I64, value: 0n };

      default:
        this.#unsupported(`la expresión '${node.case}'`, expr);
        return { kind: "const", type: WirType.I64, value: 0n };
    }
  }

  /** Tipo común de los operandos de un binario, tomado de sus `restype`. */
  #operandType(left: Expr, right: Expr, at: Expr): WirType {
    const fromLeft = wirTypeOf(left.restype);
    const fromRight = wirTypeOf(right.restype);
    if (fromLeft !== null) return fromLeft;
    if (fromRight !== null) return fromRight;
    this.#badType("el operando", left.restype, at);
    return WirType.I64;
  }

  // ------------------------------------------------------------------ //
  // llamadas
  // ------------------------------------------------------------------ //

  #lowerCall(expr: Expr, callee: Expr, args: readonly Expr[]): WirExpr {
    const bindings = this.#bindings.get(this.#unit);

    // 'basic.add(2.0, 3.0)' / 'stdp.println("hola")': el nombre de la
    // izquierda es una UNIDAD ligada. Si la unidad no se tradujo (es
    // confiable: la implementa el host) la llamada va a su intrínseco; si sí
    // se tradujo, es una llamada normal a su función.
    if (callee.node.case === "member") {
      const member = callee.node.member;
      const base = callee.node.obj;
      // Una variable le gana al import homónimo: 'var int stdp = 3;
      // stdp.println(...)' es un acceso a miembro sobre un entero, y el
      // intérprete lo rechaza con RT011.
      const sombreado = base.node.case === "identifier" &&
        lookup(this.#scope, base.node.name) !== null;
      const unit = base.node.case === "identifier" && !sombreado
        ? bindings?.modules.get(base.node.name)
        : undefined;
      if (unit !== undefined) {
        const index = this.#funcIndex.get(this.#key(unit, member));
        if (index !== undefined) return this.#call(index, expr, args);
      }
      const intrinsic = sombreado ? undefined : IO_INTRINSICS.get(member);
      if (intrinsic === undefined) {
        this.#unsupported(
          sombreado
            ? `'${(base.node as { name: string }).name}' es una variable, no un ` +
              `módulo: '.${member}' sobre su valor`
            : `la llamada a '${member}'`,
          expr);
        return { kind: "const", type: WirType.VOID, value: 0n };
      }
      return this.#lowerPrint(expr, args, intrinsic.newline);
    }

    if (callee.node.case !== "identifier") {
      this.#unsupported("una llamada cuyo destino no es un nombre", expr);
      return { kind: "const", type: WirType.I64, value: 0n };
    }

    const name = callee.node.name;
    // Un nombre pelado se busca en ESTA unidad primero: una función propia
    // gana sobre lo importado, como en el frontend.
    const own = this.#funcIndex.get(this.#key(this.#unit, name));
    if (own !== undefined) return this.#call(own, expr, args);

    // ...y si no, contra lo que un '#from lib #import f' trajo al ámbito.
    const imported = bindings?.functions.get(name);
    if (imported !== undefined) {
      const index = this.#funcIndex.get(this.#key(imported.unit, imported.name));
      if (index !== undefined) return this.#call(index, expr, args);
    }

    // 'print(x)' sin cualificar (import de miembro) también es del host.
    const intrinsic = IO_INTRINSICS.get(name);
    if (intrinsic !== undefined) {
      return this.#lowerPrint(expr, args, intrinsic.newline);
    }

    this.#unsupported(`la llamada a '${name}' (sin cuerpo en esta imagen)`, expr);
    return { kind: "const", type: WirType.I64, value: 0n };
  }

  /** Llamada ya resuelta a un índice del WIR. */
  #call(index: number, expr: Expr, args: readonly Expr[]): WirExpr {
    const signature = this.#signatures[index]!;
    const lowered = args.map((arg, i) => this.#lowerExpr(arg, signature.params[i] ?? null));
    return { kind: "call", type: signature.result, func: index, args: lowered };
  }

  /**
   * `print` / `println` / `printf`: escribe el argumento y, si toca, el salto.
   *
   * No construye una cadena: un f-string se convierte en una secuencia de
   * escrituras (texto constante o valor que formatea el host). La cadena
   * CALCULADA (`a + b`, `cast<str>(x)`) da `WEB102`.
   */
  #lowerPrint(expr: Expr, args: readonly Expr[], newline: boolean): WirExpr {
    const items: PrintItem[] = [];
    const first = args[0];
    if (first !== undefined) this.#printItems(first, items);
    if (newline) items.push({ text: "\n" });

    // Los textos contiguos se funden: 'println("hola")' es una sola escritura
    // de "hola\n". Va aquí y no en los emisores porque es del programa.
    const writes: WirExpr[] = [];
    let pending = "";
    const flush = () => {
      if (pending !== "") {
        writes.push(this.#writeText(pending));
        pending = "";
      }
    };
    for (const item of items) {
      if ("text" in item) pending += item.text;
      else { flush(); writes.push(item.write); }
    }
    flush();

    if (writes.length === 0) return { kind: "const", type: WirType.VOID, value: 0n };
    if (writes.length === 1) return writes[0]!;
    return { kind: "seq", type: WirType.VOID, exprs: writes };
  }

  /** Descompone lo que se va a imprimir en textos constantes y valores. */
  #printItems(value: Expr, out: PrintItem[]): void {
    if (value.node.case === "literal" &&
        (value.node.literal.kind === "str" || value.node.literal.kind === "char")) {
      out.push({ text: String(value.node.literal.value) });
      return;
    }
    // f-string: sus segmentos, en orden.
    if (value.node.case === "interp") {
      for (const part of value.node.parts) {
        if (part.case === "text") {
          out.push({ text: part.text });
        } else if (part.repr || (part.spec ?? "") !== "") {
          // ignorarlo imprimiría otro texto sin decir nada
          this.#bag.add(
            WebCode.CODEGEN_STRING,
            "el formato de una interpolación ('!r', ':08b', ':.2f'...) todavía " +
              "no lo tiene el target web v2",
            part.expr,
          );
        } else {
          this.#printItems(part.expr, out);
        }
      }
      return;
    }
    // cualquier otra expresión: se evalúa y su VALOR va al host, que lo
    // formatea.
    const host = this.#writeHostFor(value);
    if (host === null) {
      this.#bag.add(
        WebCode.CODEGEN_STRING,
        "el codegen del target web v2 imprime literales, f-strings y valores " +
          "de tipo int/float/bool/char/str" +
          (value.restype === null
            ? ""
            : `; '${describeType(value.restype)}' no es ninguno de ellos`),
        value,
      );
      return;
    }
    out.push({
      write: {
        kind: "call.host",
        type: WirType.VOID,
        host: this.#hostIndex(host.host),
        args: [this.#lowerExpr(value, host.type)],
      },
    });
  }

  /**
   * Primitiva del host que sabe escribir este valor, según su tipo de
   * suriaX — no el del WIR: `bool` y `char` son los dos `i32`, y el host
   * tiene que escribir `true`, no `1`.
   */
  #writeHostFor(value: Expr): { host: number; type: WirType } | null {
    switch (value.restype?.kind) {
      case TypeKind.INT: return { host: Host.WRITE_INT, type: WirType.I64 };
      case TypeKind.FLOAT: return { host: Host.WRITE_FLOAT, type: WirType.F64 };
      case TypeKind.BOOL: return { host: Host.WRITE_BOOL, type: WirType.I32 };
      case TypeKind.CHAR: return { host: Host.WRITE_CHAR, type: WirType.I32 };
      case TypeKind.STR: return { host: Host.WRITE_STR, type: WirType.I32 };
      default: return null;
    }
  }

  /** Escritura de un texto CONSTANTE: al data segment y por offset/longitud. */
  #writeText(text: string): WirExpr {
    const id = this.#intern(text);
    const entry = this.#strings[id]!;
    return {
      kind: "call.host",
      type: WirType.VOID,
      host: this.#hostIndex(Host.WRITE),
      args: [
        { kind: "const", type: WirType.I32, value: BigInt(entry.offset) },
        { kind: "const", type: WirType.I32, value: BigInt(entry.bytes.length) },
      ],
    };
  }

  /** Constantes de cadena deduplicadas: dos `println("hola")` comparten bytes. */
  #intern(text: string): number {
    const existing = this.#stringByText.get(text);
    if (existing !== undefined) return existing;
    const bytes = encodeUtf8(text);
    const id = this.#strings.length;
    this.#strings.push({ offset: this.#dataSize, bytes, text });
    this.#stringByText.set(text, id);
    this.#dataSize += bytes.length;
    return id;
  }
}

/** Valor cero de un tipo, para los locales sin inicializador. */
function zeroOf(type: WirType): WirExpr {
  return type === WirType.F64
    ? { kind: "const", type, value: 0 }
    : { kind: "const", type: type === WirType.VOID ? WirType.I64 : type, value: 0n };
}

/** `Type` del HIR -> tipo del WIR, o `null` si no es representable. */
export function wirTypeOf(type: Type | null): WirType | null {
  if (type === null) return null;
  switch (type.kind) {
    case TypeKind.INT: return WirType.I64;
    case TypeKind.FLOAT: return WirType.F64;
    case TypeKind.BOOL: return WirType.I32;
    // 'char' es un code point y cabe en un i32; comparte tipo con 'bool', y
    // lo que decide cómo se escribe es el tipo de suriaX.
    case TypeKind.CHAR: return WirType.I32;
    // 'str' es el ÍNDICE de una constante (ver `#valueType`): un i32 más.
    case TypeKind.STR: return WirType.I32;
    case TypeKind.VOID: return WirType.VOID;
    default: return null;
  }
}

function describeType(type: Type): string {
  switch (type.kind) {
    case TypeKind.STR: return "str";
    case TypeKind.CHAR: return "char";
    // 'byte' todavía no baja al WIR (sería un i32 enmascarado): se rechaza
    // con su nombre, en vez de un "no representable" que no dice qué es
    case TypeKind.BYTE: return "byte";
    case TypeKind.NOMINAL: return type.name;
    case TypeKind.POINTER: return "puntero";
    case TypeKind.NULLABLE: return "nullable";
    case TypeKind.ERROR: return "error";
    default: return "no representable";
  }
}
