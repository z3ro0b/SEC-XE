from __future__ import annotations

class ConstantDecoder:
    """Decode assembler C'...' and X'...' constants into bytes."""
    @staticmethod
    def is_constant(text: str) -> bool:
        return bool(text and len(text) >= 3 and text[0].upper() in ("C", "X") and text[1] == "'" and text[-1] == "'")

    def to_bytes(self, text: str) -> bytes:
        if not self.is_constant(text):
            raise ValueError("Invalid constant format.")
        value = text[2:-1]
        if text[0].upper() == "C":
            try:
                return value.encode("ascii")
            except UnicodeEncodeError as exc:
                raise ValueError("Character constants must contain ASCII characters.") from exc
        if not value or len(value) % 2:
            raise ValueError("Hexadecimal constant must have an even number of digits.")
        try:
            return bytes.fromhex(value)
        except ValueError as exc:
            raise ValueError("Invalid hexadecimal constant.") from exc
