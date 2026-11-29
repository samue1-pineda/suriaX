/**
 * ALCANZABILIDAD: qué nombres usa cada declaración y cuáles son raíces.
 */
import { type Block, type Decl, type Expr, type IfStmt, type Stmt, type Type, TypeKind, testBlocks } from "../../hir/schema.ts";

// --------------------------------------------------------------------------- //
// alcanzabilidad
// --------------------------------------------------------------------------- //

/**
 * Recolecta los nombres que una declaración referencia: identificadores,
 * nombres de miembro (una llamada entre unidades es `stdp.println`) y
 * nombres de tipos nominales. Sobre-aproximar es seguro; sub-aproximar
 * borraría código vivo.
 */
export function collectNames(decl: Decl, out: Set<string>): void {
  switch (decl.node.case) {
    case "function": {
      const fn = decl.node.fn;
      for (const p of fn.params) typeNames(p.type, out);
      typeNames(fn.returnType, out);
      if (fn.body !== null) blockNames(fn.body, out);
      return;
    }
    case "struct":
      for (const f of decl.node.struct.fields) typeNames(f.type, out);
      return;
    case "enum":
      for (const item of decl.node.enumDecl.items) {
        if (item.value !== null) exprNames(item.value, out);
      }
      return;
    case "test":
      for (const parte of testBlocks(decl.node.test)) blockNames(parte, out);
      return;
    case "statement":
      stmtNames(decl.node.stmt, out);
      return;
    default:
      return;
  }
}

function typeNames(type: Type | null, out: Set<string>): void {
  for (let t = type; t !== null; t = t.inner) {
    if (t.kind === TypeKind.NOMINAL && t.name !== "") out.add(t.name);
  }
}

function blockNames(block: Block, out: Set<string>): void {
  for (const stmt of block.statements) stmtNames(stmt, out);
}

function stmtNames(stmt: Stmt, out: Set<string>): void {
  const node = stmt.node;
  switch (node.case) {
    case "block": blockNames(node.block, out); return;
    case "varDecl":
      typeNames(node.type, out);
      if (node.value !== null) exprNames(node.value, out);
      return;
    case "typeDecl":
      if (node.value !== null) exprNames(node.value, out);
      return;
    case "if": ifNames(node.ifStmt, out); return;
    case "while":
      exprNames(node.condition, out);
      blockNames(node.body, out);
      return;
    case "match":
      exprNames(node.subject, out);
      for (const arm of node.cases) {
        exprNames(arm.pattern, out);
        stmtNames(arm.body, out);
      }
      return;
    case "return":
      if (node.value !== null) exprNames(node.value, out);
      return;
    case "move": exprNames(node.target, out); return;
    case "free": exprNames(node.target, out); return;
    case "expr": exprNames(node.expr, out); return;
    case "throw": exprNames(node.value, out); return;
    case "try":
      blockNames(node.tryBlock, out);
      for (const rama of node.catches) blockNames(rama.block, out);
      return;
    case "expect":
      exprNames(node.condition, out);
      if (node.body !== null) blockNames(node.body, out);
      return;
    case "importBinding":
      out.add(node.name);
      if (node.member !== "") out.add(node.member);
      return;
    case "break":
    case "continue":
    case "none":
      return;
  }
}

function ifNames(node: IfStmt, out: Set<string>): void {
  exprNames(node.condition, out);
  blockNames(node.thenBlock, out);
  switch (node.elseBranch.case) {
    case "block": blockNames(node.elseBranch.block, out); return;
    case "if": ifNames(node.elseBranch.ifStmt, out); return;
    case "none": return;
  }
}

function exprNames(expr: Expr, out: Set<string>): void {
  typeNames(expr.restype, out);
  const node = expr.node;
  switch (node.case) {
    case "identifier": out.add(node.name); return;
    case "literal":
    case "none":
      return;
    case "interp":
      for (const part of node.parts) {
        if (part.case === "expr") exprNames(part.expr, out);
      }
      return;
    case "unary": exprNames(node.operand, out); return;
    case "addrOf": exprNames(node.operand, out); return;
    case "binary":
      exprNames(node.left, out);
      exprNames(node.right, out);
      return;
    case "assignment":
      exprNames(node.target, out);
      exprNames(node.value, out);
      return;
    case "call":
      exprNames(node.callee, out);
      for (const arg of node.args) exprNames(arg, out);
      if (node.hook !== null) out.add(node.hook.ownerType);
      return;
    case "index":
      exprNames(node.obj, out);
      exprNames(node.index, out);
      return;
    case "member":
      // el nombre del miembro puede ser una función de otra unidad
      // ('stdp.println') o un item de enum ('Color.RED').
      out.add(node.member);
      exprNames(node.obj, out);
      return;
    case "structLiteral":
      out.add(node.typeName);
      for (const value of node.values) exprNames(value, out);
      return;
    case "cast":
      typeNames(node.type, out);
      exprNames(node.value, out);
      if (node.hook !== null) out.add(node.hook.ownerType);
      return;
    case "sizeof":
      typeNames(node.type, out);
      if (node.hook !== null) out.add(node.hook.ownerType);
      return;
  }
}

/** Nombre bajo el que una declaración se referencia (o `null` si no se nombra). */
export function declName(decl: Decl): string | null {
  switch (decl.node.case) {
    case "function": return decl.node.fn.name;
    case "struct": return decl.node.struct.name;
    case "enum": return decl.node.enumDecl.name;
    default: return null;
  }
}

/**
 * Una declaración que SIEMPRE se conserva: directivas (el linker las
 * necesita), sentencias de nivel de módulo (se ejecutan), `#extern` (lo
 * revisa la política, no el DCE) y nodos malformados (que se reporten,
 * no que desaparezcan).
 */
export function isAnchor(decl: Decl): boolean {
  switch (decl.node.case) {
    case "function":
    case "struct":
    case "enum":
    case "test":
      return false;
    default:
      return true;
  }
}
