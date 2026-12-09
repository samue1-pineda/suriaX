"""Errores de la Semántica (``SEM0xx``), un archivo por tema."""

from __future__ import annotations

from .base import SemanticError, MissingHandlerError
from .names import UndefinedSymbolError, DuplicateSymbolError, ImmutableAssignmentError, VisibilityViolationError, GlobalUsedTooEarlyError
from .ownership import UseAfterMoveError, DoubleMoveError, UseAfterFreeError, DoubleFreeError, InvalidAddressOfError, InvalidFreeTargetError, ReadOnlyPointerWriteError, ImplicitOwnershipCopyError, ThrowInDestructorError, MoveOutOfBorrowError, DanglingAddressError, TemporaryMutationError
from .hooks import InvalidHookSignatureError, DuplicateHookError, UnknownHookError, TraitNotSatisfiedError, InvalidDunderSignatureError
from .calls import CallArityError, NotCallableError, InvalidFunctionValueError, LambdaOutOfPlaceError, FunctionParameterEscapeError, LambdaBorrowConflictError
from .libraries import LibraryNotFoundError, InvalidLibraryError, UnknownLibraryMemberError
from .types import InvalidCastError, InvalidValueTypeError, InfiniteSizeTypeError, TypeArityError, IncompleteStructLiteralError, NotIndexableError, ContainerOverflowError, LiteralDivisionByZeroError, UninitializedVariableError, NarrowerTypeInSignatureWarning
from .generics import GenericOwnerCopyError, GenericNotOrderableError, UnboundedGenericMemberError
from .flow import ExpressionTooDeepError, NonExhaustiveMatchError, DuplicateCaseError, ExpressionWithoutEffectError, UnreachableCodeWarning

__all__ = ["SemanticError", "InvalidValueTypeError", "InfiniteSizeTypeError", "TypeArityError", "IncompleteStructLiteralError", "NonExhaustiveMatchError", "NotIndexableError", "ImplicitOwnershipCopyError", "MissingHandlerError", "LambdaOutOfPlaceError", "FunctionParameterEscapeError", "LambdaBorrowConflictError", "UndefinedSymbolError", "DuplicateSymbolError", "ImmutableAssignmentError", "UseAfterMoveError", "DoubleMoveError", "InvalidHookSignatureError", "DuplicateHookError", "CallArityError", "LibraryNotFoundError", "InvalidLibraryError", "UnknownLibraryMemberError", "UseAfterFreeError", "DoubleFreeError", "InvalidAddressOfError", "InvalidFreeTargetError", "ReadOnlyPointerWriteError", "InvalidCastError", "ExpressionTooDeepError", "UnknownHookError", "VisibilityViolationError", "TraitNotSatisfiedError", "InvalidDunderSignatureError", "ContainerOverflowError", "ThrowInDestructorError", "LiteralDivisionByZeroError", "MoveOutOfBorrowError", "DanglingAddressError", "GenericOwnerCopyError", "GenericNotOrderableError", "UninitializedVariableError", "TemporaryMutationError", "NotCallableError", "UnboundedGenericMemberError", "InvalidFunctionValueError", "GlobalUsedTooEarlyError", "DuplicateCaseError", "ExpressionWithoutEffectError", "UnreachableCodeWarning", "NarrowerTypeInSignatureWarning"]
