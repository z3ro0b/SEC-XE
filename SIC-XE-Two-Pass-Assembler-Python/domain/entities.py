"""Domain objects shared by the SIC/SIC-XE assembler modules."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Sequence

class InstructionSet(Enum):
    SIC = "sic"
    SIC_XE = "sicxe"

class Severity(Enum):
    WARNING = "Warning"
    ERROR = "Error"

@dataclass(frozen=True)
class Diagnostic:
    line_number: int
    severity: Severity
    message: str
    def __str__(self) -> str:
        return f"Line {self.line_number}: {self.severity.value}: {self.message}"

@dataclass
class DiagnosticCollection:
    items: list[Diagnostic] = field(default_factory=list)
    @property
    def has_errors(self) -> bool:
        return any(d.severity is Severity.ERROR for d in self.items)
    def error(self, line_number: int, message: str) -> None:
        self.items.append(Diagnostic(line_number, Severity.ERROR, message))
    def warning(self, line_number: int, message: str) -> None:
        self.items.append(Diagnostic(line_number, Severity.WARNING, message))

@dataclass
class SourceStatement:
    line_number: int
    raw_text: str
    label: Optional[str] = None
    operation: Optional[str] = None
    is_extended: bool = False
    operand: Optional[str] = None
    comment: Optional[str] = None
    @property
    def is_comment_or_blank(self) -> bool:
        return not self.operation and not self.label

@dataclass(frozen=True)
class InstructionSpec:
    mnemonic: str
    opcode: int
    formats: tuple[int, ...]

class SymbolRelocation(Enum):
    ABSOLUTE = "A"
    RELATIVE = "R"

@dataclass
class SymbolEntry:
    name: str
    value: int = 0
    block_number: int = 0
    kind: SymbolRelocation = SymbolRelocation.RELATIVE
    line_number: int = 0
    is_resolved: bool = True

@dataclass
class LiteralEntry:
    text: str
    value: bytes
    line_number: int
    address: Optional[int] = None
    block_number: int = 0

@dataclass
class ProgramBlockInfo:
    name: str
    number: int
    location_counter: int = 0
    start_address: int = 0
    length: int = 0

class AddressMode(Enum):
    SIMPLE = "simple"
    IMMEDIATE = "immediate"
    INDIRECT = "indirect"

@dataclass(frozen=True)
class ParsedOperand:
    mode: AddressMode
    is_indexed: bool
    is_literal: bool
    expression: str

@dataclass
class IntermediateStatement:
    source: SourceStatement
    block_number: int = 0
    block_offset: int = 0
    address: int = 0
    size: int = 0
    format: int = 0
    instruction: Optional[InstructionSpec] = None
    is_literal: bool = False
    object_code: Optional[bytes] = None

@dataclass
class RelocationTerm:
    symbol: str
    sign: str

class ExpressionKind(Enum):
    ABSOLUTE = "absolute"
    RELATIVE = "relative"
    EXTERNAL = "external"
    DEFERRED = "deferred"

@dataclass
class ExpressionValue:
    value: int
    kind: ExpressionKind
    terms: list[RelocationTerm] = field(default_factory=list)

@dataclass
class ControlSectionInfo:
    name: str
    start_address: int
    length: int = 0
    first_executable_address: Optional[int] = None
    symbols: object = None
    literals: object = None
    blocks: object = None
    external_definitions: list[str] = field(default_factory=list)
    external_references: list[str] = field(default_factory=list)
    lines: list[IntermediateStatement] = field(default_factory=list)
    modifications: list["ModificationEntry"] = field(default_factory=list)

@dataclass
class ExpressionEnvironment:
    section: ControlSectionInfo
    current_address: int
    current_block_number: int
    line_number: int
    addresses_are_final: bool = False

@dataclass
class ModificationEntry:
    address: int
    length_half_bytes: int
    sign: str = "+"
    symbol: str = ""
    def to_record(self) -> str:
        return f"M^{self.address & 0xFFFFFF:06X}^{self.length_half_bytes:02X}^{self.sign}{self.symbol}"

@dataclass
class EncodedBytes:
    data: bytes = b""
    modifications: list[ModificationEntry] = field(default_factory=list)

@dataclass
class FirstPassResult:
    instruction_set: InstructionSet
    sections: list[ControlSectionInfo]

@dataclass
class AssemblyOutcome:
    instruction_set: InstructionSet
    sections: list[ControlSectionInfo]
    diagnostics: DiagnosticCollection
    object_programs: list["ObjectProgramData"] = field(default_factory=list)
    @property
    def success(self) -> bool:
        return not self.diagnostics.has_errors

# Object-program records
@dataclass
class RecordBase:
    def to_record(self) -> str:
        raise NotImplementedError

def _pad_name(name: str) -> str:
    return (name[:6]).ljust(6)

@dataclass
class HeaderEntry(RecordBase):
    program_name: str
    start_address: int
    length: int
    def to_record(self) -> str:
        return f"H^{_pad_name(self.program_name)}^{self.start_address & 0xFFFFFF:06X}^{self.length & 0xFFFFFF:06X}"

@dataclass
class DefineEntry(RecordBase):
    definitions: list[tuple[str, int]]
    def to_record(self) -> str:
        return "D^" + "^".join(f"{_pad_name(n)}^{a & 0xFFFFFF:06X}" for n, a in self.definitions)

@dataclass
class ReferEntry(RecordBase):
    names: list[str]
    def to_record(self) -> str:
        return "R^" + "^".join(_pad_name(n) for n in self.names)

@dataclass
class TextEntry(RecordBase):
    start_address: int
    object_codes: list[bytes]
    def to_record(self) -> str:
        length = sum(len(code) for code in self.object_codes)
        return f"T^{self.start_address:06X}^{length:02X}^" + "^".join(c.hex().upper() for c in self.object_codes)

@dataclass
class EndEntry(RecordBase):
    first_executable_address: Optional[int] = None
    def to_record(self) -> str:
        return f"E^{self.first_executable_address & 0xFFFFFF:06X}" if self.first_executable_address is not None else "E"

@dataclass
class ObjectProgramData:
    section_name: str
    records: list[RecordBase]
