/**
 * LECTURAS de variables: cuántas veces se usa cada nombre en un bloque.
 */
import type { Block, Expr, IfStmt, Stmt } from "../../hir/schema.ts";

// --------------------------------------------------------------------------- //
// lecturas de variables
// --------------------------------------------------------------------------- //

export interface NameUse {
  /** Cuántas veces se LEE cada nombre (el destino de una asignación cuenta). */
  readonly reads: Map<string, number>;
  /** Cuántas veces se DECLARA cada nombre (>1 = sombreado: no se toca). */
  readonly decls: Map<string, number>;
}

function bump(map: Map<string, number>, name: string): void {
  map.set(name, (map.get(name) ?? 0) + 1);
}

/**
 * Cuenta usos de nombres en un cuerpo de función.
 *
 * El destino de una asignación se cuenta como LECTURA a propósito: si `x`
 * se asigna en algún sitio, conservar su declaración es lo correcto (la
 * alternativa —borrar la variable y todas sus escrituras— exige un análisis
 * de flujo que esta pasada no hace).
 */
export function collectUses(block: Block, uses: NameUse): void {
  for (const stmt of block.statements) collectStmtUses(stmt, uses);
}

function collectStmtUses(stmt: Stmt, uses: NameUse): void {
  const node = stmt.node;
  switch (node.case) {
    case "block":
      collectUses(node.block, uses);
      return;
    case "varDecl":
      bump(uses.decls, node.name);
      if (node.value !== null) collectExprUses(node.value, uses);
      return;
    case "typeDecl":
      bump(uses.decls, node.name);
      if (node.value !== null) collectExprUses(node.value, uses);
      return;
    case "if":
      collectIfUses(node.ifStmt, uses);
      return;
    case "while":
      collectExprUses(node.condition, uses);
      collectUses(node.body, uses);
      return;
    case "match":
      collectExprUses(node.subject, uses);
      for (const arm of node.cases) {
        collectExprUses(arm.pattern, uses);
        collectStmtUses(arm.body, uses);
      }
      return;
    case "return":
      if (node.value !== null) collectExprUses(node.value, uses);
      return;
    case "move":
      collectExprUses(node.target, uses);
      return;
    case "free":
      collectExprUses(node.target, uses);
      return;
    case "expr":
      collectExprUses(node.expr, uses);
      return;
    case "throw":
      collectExprUses(node.value, uses);
      return;
    case "try":
      collectUses(node.tryBlock, uses);
      for (const rama of node.catches) {
        bump(uses.decls, rama.name);
        collectUses(rama.block, uses);
      }
      return;
    case "expect":
      collectExprUses(node.condition, uses);
      if (node.body !== null) collectUses(node.body, uses);
      return;
    case "importBinding":
      bump(uses.decls, node.name);
      return;
    case "break":
    case "continue":
    case "none":
      return;
  }
}

function collectIfUses(node: IfStmt, uses: NameUse): void {
  collectExprUses(node.condition, uses);
  collectUses(node.thenBlock, uses);
  switch (node.elseBranch.case) {
    case "block": collectUses(node.elseBranch.block, uses); return;
    case "if": collectIfUses(node.elseBranch.ifStmt, uses); return;
    case "none": return;
  }
}

function collectExprUses(expr: Expr, uses: NameUse): void {
  const node = expr.node;
  switch (node.case) {
    case "identifier":
      bump(uses.reads, node.name);
      return;
    case "literal":
    case "none":
      return;
    case "interp":
      for (const part of node.parts) {
        if (part.case === "expr") collectExprUses(part.expr, uses);
      }
      return;
    case "unary":
      collectExprUses(node.operand, uses);
      return;
    case "addrOf":
      collectExprUses(node.operand, uses);
      return;
    case "binary":
      collectExprUses(node.left, uses);
      collectExprUses(node.right, uses);
      return;
    case "assignment":
      collectExprUses(node.target, uses); // escribir cuenta como usar
      collectExprUses(node.value, uses);
      return;
    case "call":
      collectExprUses(node.callee, uses);
      for (const arg of node.args) collectExprUses(arg, uses);
      return;
    case "index":
      collectExprUses(node.obj, uses);
      collectExprUses(node.index, uses);
      return;
    case "member":
      collectExprUses(node.obj, uses);
      return;
    case "structLiteral":
      for (const value of node.values) collectExprUses(value, uses);
      return;
    case "cast":
      collectExprUses(node.value, uses);
      return;
    case "sizeof":
      return;
  }
}
