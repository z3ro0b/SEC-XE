import json
from pathlib import Path
from domain.entities import InstructionSpec

class OpcodeCatalogStore:
    def __init__(self):
        self._items: dict[str, InstructionSpec] = {}

    def load(self, path: str) -> None:
        source = Path(path)
        if not source.is_file():
            raise FileNotFoundError(f"Instruction set file was not found: {source}")
        data = json.loads(source.read_text(encoding="utf-8-sig"))
        if not isinstance(data, list):
            raise ValueError("Instruction set JSON must contain a list.")
        loaded: dict[str, InstructionSpec] = {}
        for row in data:
            try:
                mnemonic = str(row.get("Mnemonic", row.get("mnemonic", ""))).strip().upper()
                opcode = int(str(row.get("Opcode", row.get("opcode", ""))), 16)
                formats = tuple(int(x) for x in row.get("Formats", row.get("formats", [])))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid instruction definition: {row!r}") from exc
            if not mnemonic or not 0 <= opcode <= 255 or any(f not in (1, 2, 3, 4) for f in formats):
                raise ValueError(f"Invalid instruction definition: {row!r}")
            if mnemonic in loaded:
                raise ValueError(f"Duplicate instruction mnemonic: {mnemonic}")
            loaded[mnemonic] = InstructionSpec(mnemonic, opcode, formats)
        self._items = loaded

    def get(self, mnemonic: str):
        return self._items.get(mnemonic.upper())

    def all(self):
        return list(self._items.values())
