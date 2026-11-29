/**
 * LIMPIEZA de bloques: quitar lo que no se lee y lo que sigue a un terminador.
 */
import type { Block, IfStmt, Stmt } from "../../hir/schema.ts";
import type { Counters } from "./options.ts";
import { isPure, isTerminator } from "./purity.ts";
import { type NameUse, collectUses } from "./uses.ts";

// --------------------------------------------------------------------------- //
// limpieza de bloques
// --------------------------------------------------------------------------- //

interface CleanCtx {
  readonly uses: NameUse;
  readonly counters: Counters;
}

/**
 * Limpia un bloque. Devuelve **el mismo objeto** si no hubo cambios, para
 * no reconstruir árboles intactos (el 90% de los bloques de un programa).
 */
function cleanBlock(block: Block, ctx: CleanCtx): Block {
  let out: Stmt[] | null = null;

  for (let i = 0; i < block.statements.length; i++) {
    const stmt = block.statements[i]!;
    const cleaned = cleanStmt(stmt, ctx);

    if (cleaned === null) {
      out ??= block.statements.slice(0, i);
      continue;
    }
    if (out !== null) out.push(cleaned);
    else if (cleaned !== stmt) {
      out = block.statements.slice(0, i);
      out.push(cleaned);
    }

    // todo lo que siga a un terminador es inalcanzable.
    if (isTerminator(cleaned) && i + 1 < block.statements.length) {
      out ??= block.statements.slice(0, i + 1);
      ctx.counters.unreachableStatements += block.statements.length - i - 1;
      break;
    }
  }
  return out === null ? block : { statements: out };
}

/** `null` = la sentencia se elimina. */
export function cleanStmt(stmt: Stmt, ctx: CleanCtx): Stmt | null {
  const node = stmt.node;
  switch (node.case) {
    case "expr":
      if (isPure(node.expr)) {
        ctx.counters.pureStatements++;
        return null;
      }
      return stmt;

    case "varDecl": {
      const read = ctx.uses.reads.get(node.name) ?? 0;
      const declared = ctx.uses.decls.get(node.name) ?? 0;
      const initPure = node.value === null || isPure(node.value);
      // 'declared > 1' = el nombre se declara en más de un scope del cuerpo:
      // sin resolución de scopes no se puede saber a cuál pertenece cada
      // lectura, así que se conserva.
      if (read === 0 && declared === 1 && initPure) {
        ctx.counters.deadVars++;
        return null;
      }
      return stmt;
    }

    case "block": {
      const cleaned = cleanBlock(node.block, ctx);
      return cleaned === node.block ? stmt : { ln: stmt.ln, col: stmt.col, node: { case: "block", block: cleaned } };
    }

    case "if": {
      const cleaned = cleanIf(node.ifStmt, ctx);
      return cleaned === node.ifStmt ? stmt : { ln: stmt.ln, col: stmt.col, node: { case: "if", ifStmt: cleaned } };
    }

    case "while": {
      const body = cleanBlock(node.body, ctx);
      return body === node.body
        ? stmt
        : { ln: stmt.ln, col: stmt.col, node: { case: "while", condition: node.condition, body } };
    }

    case "match": {
      let changed = false;
      const cases = node.cases.map((arm) => {
        const body = cleanStmt(arm.body, ctx);
        if (body === arm.body) return arm;
        changed = true;
        // un brazo no puede quedarse SIN cuerpo (el esquema lo exige): si su
        // única sentencia era eliminable, queda un bloque vacío.
        const empty: Stmt = {
          ln: arm.body.ln, col: arm.body.col,
          node: { case: "block", block: { statements: [] } },
        };
        return { pattern: arm.pattern, body: body ?? empty };
      });
      return changed
        ? { ln: stmt.ln, col: stmt.col, node: { case: "match", subject: node.subject, cases } }
        : stmt;
    }

    case "try": {
      const tryBlock = cleanBlock(node.tryBlock, ctx);
      const catches = node.catches.map((rama) => {
        const block = cleanBlock(rama.block, ctx);
        return block === rama.block ? rama : { ...rama, block };
      });
      const finallyBlock = node.finallyBlock === null
        ? null
        : cleanBlock(node.finallyBlock, ctx);
      const igual = tryBlock === node.tryBlock &&
        catches.every((rama, i) => rama === node.catches[i]) &&
        finallyBlock === node.finallyBlock;
      return igual
        ? stmt
        : {
            ln: stmt.ln, col: stmt.col,
            node: { case: "try", tryBlock, catches, finallyBlock },
          };
    }

    case "expect": {
      if (node.body === null) return stmt;
      const body = cleanBlock(node.body, ctx);
      return body === node.body
        ? stmt
        : { ln: stmt.ln, col: stmt.col, node: { ...node, body } };
    }

    default:
      return stmt;
  }
}

function cleanIf(node: IfStmt, ctx: CleanCtx): IfStmt {
  const thenBlock = cleanBlock(node.thenBlock, ctx);
  let elseBranch = node.elseBranch;
  switch (node.elseBranch.case) {
    case "block": {
      const block = cleanBlock(node.elseBranch.block, ctx);
      if (block !== node.elseBranch.block) elseBranch = { case: "block", block };
      break;
    }
    case "if": {
      const ifStmt = cleanIf(node.elseBranch.ifStmt, ctx);
      if (ifStmt !== node.elseBranch.ifStmt) elseBranch = { case: "if", ifStmt };
      break;
    }
    case "none":
      break;
  }
  return thenBlock === node.thenBlock && elseBranch === node.elseBranch
    ? node
    : { condition: node.condition, thenBlock, elseBranch };
}

/** Limpia el cuerpo de una función/test con sus propias cuentas de uso. */
export function cleanBody(body: Block, counters: Counters): Block {
  const uses: NameUse = { reads: new Map(), decls: new Map() };
  collectUses(body, uses);
  return cleanBlock(body, { uses, counters });
}
