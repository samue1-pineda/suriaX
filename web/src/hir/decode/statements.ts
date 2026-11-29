/**
 * Sentencias y bloques.
 */
import { type Block, type CaseArm, type CatchClause, EMPTY_BLOCK, type ElseBranch, type Expr, type HookRef, type IfStmt, type Stmt, type StmtNode, type Type } from "../schema.ts";
import { Reader } from "../wire.ts";
import { MISSING_EXPR, MISSING_STMT } from "./common.ts";
import { decodeExpr } from "./expressions.ts";
import { inlineType, pooledType, pools } from "./pools.ts";
import { decodeHookRef, decodeType } from "./symbols.ts";

// --------------------------------------------------------------------------- //
// sentencias
// --------------------------------------------------------------------------- //

export function decodeBlock(r: Reader): Block {
  const statements: Stmt[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) statements.push(r.readMessage(decodeStmt));
    else r.skip(tag);
  }
  return { statements };
}

export function decodeStmt(r: Reader): Stmt {
  let ln = 0;
  let col = 0;
  let node: StmtNode = { case: "none" };
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 8: ln = r.readUint32(); break;
      case 16: col = r.readUint32(); break;

      case 82: node = { case: "block", block: r.readMessage(decodeBlock) }; break;
      case 90: node = r.readMessage(decodeVarDecl); break;
      case 106: node = { case: "if", ifStmt: r.readMessage(decodeIfStmt) }; break;
      case 114: node = r.readMessage(decodeWhile); break;
      case 122: node = r.readMessage(decodeMatch); break;
      case 130: node = r.readMessage(decodeReturn); break;
      case 138: r.readMessage(skipMessage); node = { case: "break" }; break;
      case 146: r.readMessage(skipMessage); node = { case: "continue" }; break;
      case 154: node = r.readMessage(decodeMove); break;
      case 162: node = r.readMessage(decodeFree); break;
      case 170: node = r.readMessage(decodeExprStmt); break;
      case 178: node = r.readMessage(decodeImportBinding); break;
      case 186: node = r.readMessage(decodeTypeDecl); break;
      case 194: node = r.readMessage(decodeThrow); break;
      case 202: node = r.readMessage(decodeTry); break;
      case 210: node = r.readMessage(decodeExpect); break;
      default: r.skip(tag);
    }
  }
  return { ln, col, node };
}

/** Message sin campos (`BreakStmt`, `ContinueStmt`): se consume y ya. */
function skipMessage(r: Reader): void {
  while (!r.eof) r.skip(r.readUint32());
}

function decodeVarDecl(r: Reader): StmtNode {
  let qualifier = "";
  let type: Type | null = null;
  let name = "";
  let value: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: qualifier = r.readString(); break;
      case 26: name = r.readString(); break;
      case 34: value = r.readMessage(decodeExpr); break;
      case 40: type = pooledType(r.readUint32()); break;
      // esquema 1: 'type' inline (tag 2); en el 2 no se lee
      case 18:
        if (pools.v1 !== null) type = inlineType(r.readMessage(decodeType));
        else r.skip(tag);
        break;
      default: r.skip(tag);
    }
  }
  return { case: "varDecl", qualifier, type, name, value };
}

function decodeTypeDecl(r: Reader): StmtNode {
  let qualifier = "";
  let name = "";
  let value: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: qualifier = r.readString(); break;
      case 18: name = r.readString(); break;
      case 26: value = r.readMessage(decodeExpr); break;
      default: r.skip(tag);
    }
  }
  return { case: "typeDecl", qualifier, name, value };
}

function decodeIfStmt(r: Reader): IfStmt {
  let condition: Expr | null = null;
  let thenBlock: Block | null = null;
  let elseBranch: ElseBranch = { case: "none" };
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: condition = r.readMessage(decodeExpr); break;
      case 18: thenBlock = r.readMessage(decodeBlock); break;
      case 26: elseBranch = { case: "block", block: r.readMessage(decodeBlock) }; break;
      case 34: elseBranch = { case: "if", ifStmt: r.readMessage(decodeIfStmt) }; break;
      default: r.skip(tag);
    }
  }
  return {
    condition: condition ?? MISSING_EXPR,
    thenBlock: thenBlock ?? EMPTY_BLOCK,
    elseBranch,
  };
}

function decodeWhile(r: Reader): StmtNode {
  let condition: Expr | null = null;
  let body: Block | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: condition = r.readMessage(decodeExpr); break;
      case 18: body = r.readMessage(decodeBlock); break;
      default: r.skip(tag);
    }
  }
  return { case: "while", condition: condition ?? MISSING_EXPR, body: body ?? EMPTY_BLOCK };
}

function decodeCaseArm(r: Reader): CaseArm {
  let pattern: Expr | null = null;
  let body: Stmt | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: pattern = r.readMessage(decodeExpr); break;
      case 18: body = r.readMessage(decodeStmt); break;
      default: r.skip(tag);
    }
  }
  return { pattern: pattern ?? MISSING_EXPR, body: body ?? MISSING_STMT };
}

function decodeMatch(r: Reader): StmtNode {
  let subject: Expr | null = null;
  const cases: CaseArm[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: subject = r.readMessage(decodeExpr); break;
      case 18: cases.push(r.readMessage(decodeCaseArm)); break;
      default: r.skip(tag);
    }
  }
  return { case: "match", subject: subject ?? MISSING_EXPR, cases };
}

function decodeReturn(r: Reader): StmtNode {
  let value: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) value = r.readMessage(decodeExpr);
    else r.skip(tag);
  }
  return { case: "return", value };
}

function decodeMove(r: Reader): StmtNode {
  let target: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) target = r.readMessage(decodeExpr);
    else r.skip(tag);
  }
  return { case: "move", target: target ?? MISSING_EXPR };
}

function decodeFree(r: Reader): StmtNode {
  let target: Expr | null = null;
  let hook: HookRef | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: target = r.readMessage(decodeExpr); break;
      case 18: hook = r.readMessage(decodeHookRef); break;
      default: r.skip(tag);
    }
  }
  return { case: "free", target: target ?? MISSING_EXPR, hook };
}

function decodeExprStmt(r: Reader): StmtNode {
  let expr: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) expr = r.readMessage(decodeExpr);
    else r.skip(tag);
  }
  return { case: "expr", expr: expr ?? MISSING_EXPR };
}

function decodeThrow(r: Reader): StmtNode {
  let value: Expr | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    if (tag === 10) value = r.readMessage(decodeExpr);
    else r.skip(tag);
  }
  return { case: "throw", value: value ?? MISSING_EXPR };
}

function decodeExpect(r: Reader): StmtNode {
  let condition: Expr | null = null;
  let body: Block | null = null;
  let text = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: condition = r.readMessage(decodeExpr); break;
      case 18: body = r.readMessage(decodeBlock); break;
      case 26: text = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { case: "expect", condition: condition ?? MISSING_EXPR, body, text };
}

function decodeTry(r: Reader): StmtNode {
  let tryBlock: Block | null = null;
  let finallyBlock: Block | null = null;
  const catches: CatchClause[] = [];
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: tryBlock = r.readMessage(decodeBlock); break;
      // los tags 2 y 3 (catch_name/catch_block) quedaron 'reserved' al pasar
      // de un catch unico a N ramas filtradas: se ignoran, nunca se leen como
      // si fueran una rama.
      case 34: catches.push(r.readMessage(decodeCatch)); break;
      case 42: finallyBlock = r.readMessage(decodeBlock); break;
      default: r.skip(tag);
    }
  }
  return { case: "try", tryBlock: tryBlock ?? EMPTY_BLOCK, catches, finallyBlock };
}

function decodeCatch(r: Reader): CatchClause {
  let name = "";
  let block: Block | null = null;
  let type: Type | null = null;
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: name = r.readString(); break;
      case 18: block = r.readMessage(decodeBlock); break;
      case 26: type = r.readMessage(decodeType); break;
      default: r.skip(tag);
    }
  }
  return { name, block: block ?? EMPTY_BLOCK, type };
}

function decodeImportBinding(r: Reader): StmtNode {
  let qualifier = "";
  let name = "";
  let lib = "";
  let member = "";
  while (!r.eof) {
    const tag = r.readUint32();
    switch (tag) {
      case 10: qualifier = r.readString(); break;
      case 18: name = r.readString(); break;
      case 26: lib = r.readString(); break;
      case 34: member = r.readString(); break;
      default: r.skip(tag);
    }
  }
  return { case: "importBinding", qualifier, name, lib, member };
}
