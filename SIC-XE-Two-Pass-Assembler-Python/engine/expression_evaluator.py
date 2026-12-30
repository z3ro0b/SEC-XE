from __future__ import annotations
from dataclasses import dataclass
from domain.entities import ExpressionEnvironment, ExpressionValue, ExpressionKind, RelocationTerm, SymbolRelocation

class ExpressionError(ValueError):
    pass

@dataclass
class _Part:
    value: int
    local_count: int = 0
    externals: dict[str, int] | None = None
    deferred: bool = False
    def __post_init__(self):
        if self.externals is None:
            self.externals = {}

class RelocatableExpressionEvaluator:
    """Evaluate arithmetic expressions while tracking local/external relocation."""
    def evaluate(self, expression: str, context: ExpressionEnvironment) -> ExpressionValue:
        self._text = expression
        self._tokens = self._tokenize(expression)
        self._position = 0
        if not self._tokens:
            raise ExpressionError("Empty expression.")
        value = self._parse_expression(context)
        if self._peek() is not None:
            raise ExpressionError(f"Unexpected '{self._peek()}' in expression '{expression}'.")
        return self._classify(value, context)

    @staticmethod
    def _tokenize(expression: str):
        tokens, i = [], 0
        while i < len(expression):
            char = expression[i]
            if char.isspace():
                i += 1
                continue
            if char.isdigit():
                start = i
                while i < len(expression) and expression[i].isdigit():
                    i += 1
                tokens.append(("number", expression[start:i]))
                continue
            if char.isalpha() or char in "_$":
                start = i
                while i < len(expression) and (expression[i].isalnum() or expression[i] in "_$"):
                    i += 1
                tokens.append(("symbol", expression[start:i]))
                continue
            if char in "+-*/()":
                tokens.append((char, char))
                i += 1
                continue
            raise ExpressionError(f"Illegal character '{char}' in expression '{expression}'.")
        return tokens

    def _peek(self):
        return self._tokens[self._position] if self._position < len(self._tokens) else None

    def _take(self):
        token = self._peek()
        if token is None:
            raise ExpressionError("Expression ended unexpectedly.")
        self._position += 1
        return token

    def _parse_expression(self, context):
        left = self._parse_term(context)
        while self._peek() and self._peek()[0] in ("+", "-"):
            op = self._take()[0]
            right = self._parse_term(context)
            left = self._combine(left, right, op)
        return left

    def _parse_term(self, context):
        left = self._parse_factor(context)
        while self._peek() and self._peek()[0] in ("*", "/"):
            op = self._take()[0]
            right = self._parse_factor(context)
            left = self._combine(left, right, op)
        return left

    def _parse_factor(self, context):
        kind, text = self._take()
        if kind == "number":
            return _Part(int(text))
        if kind == "symbol":
            return self._resolve_symbol(text, context)
        if kind == "*":
            return _Part(context.current_address, 1)
        if kind == "+":
            return self._parse_factor(context)
        if kind == "-":
            value = self._parse_factor(context)
            return _Part(-value.value, -value.local_count,
                         {name: -coef for name, coef in value.externals.items()}, value.deferred)
        if kind == "(":
            value = self._parse_expression(context)
            if not self._peek() or self._take()[0] != ")":
                raise ExpressionError("Missing ')' in expression.")
            return value
        raise ExpressionError(f"Unexpected '{text}' in expression.")

    @staticmethod
    def _resolve_symbol(name: str, context):
        external_names = {item.upper() for item in context.section.external_references}
        if name.upper() in external_names:
            return _Part(0, 0, {name.upper(): 1})
        symbol = context.section.symbols.get(name)
        if symbol is None:
            raise ExpressionError(f"Undefined symbol '{name}'.")
        if symbol.kind is SymbolRelocation.ABSOLUTE:
            return _Part(symbol.value, 0, {}, not symbol.is_resolved)
        other_block = (not context.addresses_are_final and symbol.block_number != context.current_block_number)
        return _Part(symbol.value, 1, {}, other_block or not symbol.is_resolved)

    @staticmethod
    def _combine(left: _Part, right: _Part, operator: str):
        deferred = left.deferred or right.deferred
        if operator in ("+", "-"):
            sign = 1 if operator == "+" else -1
            ext = dict(left.externals)
            for name, coefficient in right.externals.items():
                ext[name] = ext.get(name, 0) + sign * coefficient
                if ext[name] == 0:
                    del ext[name]
            return _Part(left.value + sign * right.value,
                         left.local_count + sign * right.local_count, ext, deferred)
        if left.local_count != 0 or right.local_count != 0 or left.externals or right.externals:
            raise ExpressionError(f"'{operator}' can only be used on absolute values.")
        if operator == "/" and right.value == 0:
            raise ExpressionError("Division by zero.")
        # C# integer division semantics: truncate toward zero.
        if operator == "*":
            calculated = left.value * right.value
        else:
            quotient = abs(left.value) // abs(right.value)
            calculated = -quotient if (left.value < 0) != (right.value < 0) else quotient
        return _Part(calculated, 0, {}, deferred)

    @staticmethod
    def _classify(value: _Part, context):
        if value.deferred:
            return ExpressionValue(value.value, ExpressionKind.DEFERRED)
        for name, coefficient in value.externals.items():
            if coefficient not in (1, -1):
                raise ExpressionError(f"Illegal relocation: external '{name}' is used {coefficient} times.")
        if value.local_count == 0 and not value.externals:
            return ExpressionValue(value.value, ExpressionKind.ABSOLUTE)
        if value.local_count not in (0, 1):
            raise ExpressionError("Illegal relocation: the expression is not absolute or a single relative value.")
        terms = []
        if value.local_count == 1:
            terms.append(RelocationTerm(context.section.name, "+"))
        terms.extend(RelocationTerm(name, "+" if coefficient > 0 else "-")
                     for name, coefficient in value.externals.items())
        return ExpressionValue(value.value,
                               ExpressionKind.EXTERNAL if value.externals else ExpressionKind.RELATIVE,
                               terms)
