from pathlib import Path
from domain.entities import AssemblyOutcome, DiagnosticCollection, InstructionSet
from catalogs.opcode_catalog import OpcodeCatalogStore
from catalogs.directive_catalog import DirectiveCatalog
from catalogs.register_catalog import RegisterCatalog
from engine.constant_parser import ConstantDecoder
from engine.operand_parser import OperandDecoder
from engine.source_parser import SourceStatementParser
from engine.expression_evaluator import RelocatableExpressionEvaluator
from engine.pass_one import FirstPassProcessor
from engine.pass_two import SecondPassProcessor
from engine.sic_encoder import SicInstructionEncoder
from engine.sic_xe_encoder import SicXeInstructionEncoder
from services.object_program_writer import ObjectProgramWriter
from services.file_access import LocalFileAccess
from services.listing_writer import AssemblyListingWriter

class AssemblyCoordinator:
    """Wire the assembler pipeline and expose a single assemble() entry point."""
    def __init__(self, instruction_set: InstructionSet):
        self.instruction_set = instruction_set
        self.opcodes = OpcodeCatalogStore()
        self.files = LocalFileAccess()
        self.directives = DirectiveCatalog()
        self.constants = ConstantDecoder()
        self.operands = OperandDecoder()
        self.expressions = RelocatableExpressionEvaluator()
        self.parser = SourceStatementParser(self.opcodes, self.directives)
        self.pass_one = FirstPassProcessor(self.opcodes, self.operands, self.constants, self.expressions)
        if instruction_set is InstructionSet.SIC:
            encoder = SicInstructionEncoder(self.operands, self.expressions)
        else:
            encoder = SicXeInstructionEncoder(self.operands, RegisterCatalog(), self.expressions)
        self.pass_two = SecondPassProcessor(encoder, self.expressions, self.constants)
        self.object_writer = ObjectProgramWriter()
        self.listing_writer = AssemblyListingWriter()

    @staticmethod
    def instruction_path(instruction_set: InstructionSet) -> Path:
        root = Path(__file__).resolve().parents[1]
        file_name = "SIC.json" if instruction_set is InstructionSet.SIC else "SICXE.json"
        return root / "Data" / "InstructionSets" / file_name

    def assemble(self, source_path: str) -> AssemblyOutcome:
        diagnostics = DiagnosticCollection()
        self.opcodes.load(str(self.instruction_path(self.instruction_set)))
        text_lines = self.files.read_source(source_path)
        if not any(line.strip() for line in text_lines):
            diagnostics.error(0, "Source file is empty.")
            return AssemblyOutcome(self.instruction_set, [], diagnostics)
        parsed = self.parser.parse(text_lines, diagnostics)
        first = self.pass_one.run(parsed, self.instruction_set, diagnostics)
        result = self.pass_two.run(first, diagnostics)
        if result.success:
            result.object_programs = self.object_writer.generate(result)
        return result

    def save(self, result: AssemblyOutcome, output_folder: str = "Output") -> None:
        folder = Path(output_folder)
        self.files.write_lines(str(folder / "output.lst"), self.listing_writer.generate_listing(result))
        self.files.write_lines(str(folder / "symbols.txt"), self.listing_writer.generate_symbol_report(result))
        if result.success:
            records = [record.to_record() for program in result.object_programs for record in program.records]
            self.files.write_lines(str(folder / "output.obj"), records)
        else:
            self.files.delete_if_exists(str(folder / "output.obj"))
