"""Los errores de sintaxis (PAR), un archivo por tema.

Este paquete reemplaza al módulo ``ParseError.py`` de un solo
archivo: cada responsabilidad vive en su propio archivo y aquí se reexporta
todo, así que ``import`` de este paquete sigue funcionando igual.
"""

from __future__ import annotations

from .base import ParseError, SyntaxError, UnexpectedTokenError, ExpectedTokenError, InvalidExpressionError, InvalidStatementError, UnexpectedEOFError, ExpressionTooDeepError
from .punctuation import MissingSemicolonError, MissingCommaError, UnexpectedCommaError, MissingColonError, UnexpectedColonError, UnclosedParenthesisError, UnclosedBracketError, UnclosedBraceError
from .declarations import DuplicatedModifierError, InvalidTypeDeclarationError, InvalidFunctionSignatureError, InvalidMatchArmError, InvalidDecoratorTargetError, InvalidMemoryQualifierError, MissingTypeAnnotationError
from .directives import UnknownDirectiveError, InvalidExternBlockError, InvalidLibraryNameError
from .blocks import ExitFromFinallyError, WithReceiverError, TestWithoutExpectError
from .aliases import syntaxError, unexpectedToken, expectedToken, missingSemicolon, missingComma, unexpectedComma, missingColon, unexpectedColon, unclosedParenthesis, unclsoedBracket, unclosedBrace, invalidExpression, invalidStatement, unexpectedEOF, duplicatedModifier, invalidTypeDeclaration, invalidFunctionSignature, invalidMatchArm, invalidDecoratorTarget, unknownDirective, invalidMemoryQualifier, missingTypeAnnotation, invalidExternBlock, expressionTooDeep, invalidLibraryName

__all__ = ["ParseError", "SyntaxError", "UnexpectedTokenError", "ExpectedTokenError", "MissingSemicolonError", "MissingCommaError", "UnexpectedCommaError", "MissingColonError", "UnexpectedColonError", "UnclosedParenthesisError", "UnclosedBracketError", "UnclosedBraceError", "InvalidExpressionError", "InvalidStatementError", "UnexpectedEOFError", "DuplicatedModifierError", "InvalidTypeDeclarationError", "InvalidFunctionSignatureError", "InvalidMatchArmError", "InvalidDecoratorTargetError", "UnknownDirectiveError", "InvalidMemoryQualifierError", "MissingTypeAnnotationError", "InvalidExternBlockError", "ExpressionTooDeepError", "InvalidLibraryNameError", "ExitFromFinallyError", "WithReceiverError", "syntaxError", "unexpectedToken", "expectedToken", "missingSemicolon", "missingComma", "unexpectedComma", "missingColon", "unexpectedColon", "unclosedParenthesis", "unclsoedBracket", "unclosedBrace", "invalidExpression", "invalidStatement", "unexpectedEOF", "duplicatedModifier", "invalidTypeDeclaration", "invalidFunctionSignature", "invalidMatchArm", "invalidDecoratorTarget", "unknownDirective", "invalidMemoryQualifier", "missingTypeAnnotation", "invalidExternBlock", "expressionTooDeep", "invalidLibraryName"]
