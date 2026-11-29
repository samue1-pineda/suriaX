"""Alias de compatibilidad con los nombres viejos (camelCase)."""

from __future__ import annotations

from .base import ExpectedTokenError, ExpressionTooDeepError, InvalidExpressionError, InvalidStatementError, SyntaxError, UnexpectedEOFError, UnexpectedTokenError
from .declarations import DuplicatedModifierError, InvalidDecoratorTargetError, InvalidFunctionSignatureError, InvalidMatchArmError, InvalidMemoryQualifierError, InvalidTypeDeclarationError, MissingTypeAnnotationError
from .directives import InvalidExternBlockError, InvalidLibraryNameError, UnknownDirectiveError
from .punctuation import MissingColonError, MissingCommaError, MissingSemicolonError, UnclosedBraceError, UnclosedBracketError, UnclosedParenthesisError, UnexpectedColonError, UnexpectedCommaError


# Alias de compatibilidad.
syntaxError = SyntaxError


unexpectedToken = UnexpectedTokenError


expectedToken = ExpectedTokenError


missingSemicolon = MissingSemicolonError


missingComma = MissingCommaError


unexpectedComma = UnexpectedCommaError


missingColon = MissingColonError


unexpectedColon = UnexpectedColonError


unclosedParenthesis = UnclosedParenthesisError


unclsoedBracket = UnclosedBracketError


unclosedBrace = UnclosedBraceError


invalidExpression = InvalidExpressionError


invalidStatement = InvalidStatementError


unexpectedEOF = UnexpectedEOFError


duplicatedModifier = DuplicatedModifierError


invalidTypeDeclaration = InvalidTypeDeclarationError


invalidFunctionSignature = InvalidFunctionSignatureError


invalidMatchArm = InvalidMatchArmError


invalidDecoratorTarget = InvalidDecoratorTargetError


unknownDirective = UnknownDirectiveError


invalidMemoryQualifier = InvalidMemoryQualifierError


missingTypeAnnotation = MissingTypeAnnotationError


invalidExternBlock = InvalidExternBlockError


expressionTooDeep = ExpressionTooDeepError


invalidLibraryName = InvalidLibraryNameError
