import tempfile
import unittest
from pathlib import Path
from domain.entities import InstructionSet
from engine.assembler_engine import AssemblyCoordinator

PROJECT = Path(__file__).resolve().parents[1]

class AssemblerRegressionTests(unittest.TestCase):
    def assemble_sample(self, instruction_set, name):
        engine = AssemblyCoordinator(instruction_set)
        return engine, engine.assemble(str(PROJECT / "Input" / name))

    def test_sic_sample_programs(self):
        for name in ("strcpy.asm", "SIC_Code3.asm"):
            with self.subTest(name=name):
                _, result = self.assemble_sample(InstructionSet.SIC, name)
                self.assertTrue(result.success, [str(d) for d in result.diagnostics.items])
                self.assertTrue(result.object_programs)

    def test_original_misspelled_reference_is_reported(self):
        _, result = self.assemble_sample(InstructionSet.SIC, "SIC_Code2.asm")
        self.assertFalse(result.success)
        self.assertTrue(any("Undefined symbol 'SRCE'" in d.message for d in result.diagnostics.items))

    def test_sicxe_format_and_base_program(self):
        _, result = self.assemble_sample(InstructionSet.SIC_XE, "sum.asm")
        self.assertTrue(result.success, [str(d) for d in result.diagnostics.items])
        records = [record.to_record() for p in result.object_programs for record in p.records]
        self.assertTrue(any(record.startswith("M^") for record in records))
        self.assertTrue(any(record.startswith("T^") for record in records))

    def test_literals_and_program_blocks(self):
        _, result = self.assemble_sample(InstructionSet.SIC_XE, "blocks.asm")
        self.assertTrue(result.success, [str(d) for d in result.diagnostics.items])
        self.assertGreaterEqual(len(result.sections[0].blocks.all()), 3)
        self.assertTrue(result.sections[0].literals.all())

    def test_control_sections_and_external_modifications(self):
        _, result = self.assemble_sample(InstructionSet.SIC_XE, "csect.asm")
        self.assertTrue(result.success, [str(d) for d in result.diagnostics.items])
        self.assertEqual(len(result.sections), 2)
        records = [record.to_record() for p in result.object_programs for record in p.records]
        self.assertTrue(any(record.startswith("D^") for record in records))
        self.assertTrue(any(record.startswith("R^") for record in records))
        self.assertTrue(any(record.startswith("M^") for record in records))

    def test_format_one_two_and_external_format_four(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "formats.asm"
            source.write_text("P START 0\n EXTREF EXT\n FIX\n CLEAR X\n SHIFTL T,2\n LDA #5\n +JSUB EXT\n RSUB\n END\n", encoding="utf-8")
            engine = AssemblyCoordinator(InstructionSet.SIC_XE)
            result = engine.assemble(str(source))
            self.assertTrue(result.success, [str(d) for d in result.diagnostics.items])
            code = b"".join(line.object_code or b"" for line in result.sections[0].lines)
            self.assertIn(bytes.fromhex("C4"), code)
            self.assertIn(bytes.fromhex("B410"), code)
            self.assertIn(bytes.fromhex("A451"), code)
            self.assertIn(bytes.fromhex("010005"), code)
            self.assertTrue(result.sections[0].modifications)

    def test_deferred_equ_across_program_blocks(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "equ.asm"
            source.write_text("P START 0\n USE A\nA1 RESB 10\n USE B\nB1 RESB 5\nDELTA EQU B1-A1\n END\n", encoding="utf-8")
            engine = AssemblyCoordinator(InstructionSet.SIC_XE)
            result = engine.assemble(str(source))
            self.assertTrue(result.success, [str(d) for d in result.diagnostics.items])
            delta = result.sections[0].symbols.get("DELTA")
            self.assertIsNotNone(delta)
            self.assertEqual(delta.value, 10)
            self.assertEqual(delta.kind.value, "A")

    def test_output_object_removed_when_assembly_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "bad.asm"
            source.write_text("BAD START 0\n LDA MISSING\n END BAD\n", encoding="utf-8")
            engine = AssemblyCoordinator(InstructionSet.SIC)
            result = engine.assemble(str(source))
            self.assertFalse(result.success)
            engine.save(result, str(Path(temp) / "out"))
            self.assertFalse((Path(temp) / "out" / "output.obj").exists())

if __name__ == "__main__":
    unittest.main()
