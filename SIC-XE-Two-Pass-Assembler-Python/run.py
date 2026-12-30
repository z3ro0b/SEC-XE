#!/usr/bin/env python3
"""Command-line interface for the SIC / SIC-XE two-pass assembler."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys
from domain.entities import InstructionSet
from engine.assembler_engine import AssemblyCoordinator


def choose_set(value: str) -> InstructionSet:
    normalized = value.strip().lower().replace("/", "")
    if normalized in ("1", "sic"):
        return InstructionSet.SIC
    if normalized in ("2", "sicxe", "xe"):
        return InstructionSet.SIC_XE
    raise argparse.ArgumentTypeError("Choose 'sic' (1) or 'sicxe' (2).")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="SIC / SIC-XE two-pass assembler")
    parser.add_argument("instruction_set", nargs="?", type=choose_set,
                        help="sic / 1 or sicxe / 2")
    parser.add_argument("source", nargs="?", help="Path to the assembly source file")
    parser.add_argument("--output", default="Output", help="Output directory (default: Output)")
    args = parser.parse_args(argv)

    instruction_set = args.instruction_set
    source = args.source
    if instruction_set is None:
        print("Choose instruction set:\n  1. SIC\n  2. SIC/XE")
        selected = input("Choice: ").strip()
        try:
            instruction_set = choose_set(selected)
        except argparse.ArgumentTypeError as exc:
            print(exc, file=sys.stderr)
            return 2
    if not source:
        source = input("Assembly source path: ").strip().strip('"')
    if not source:
        print("No source file was provided.", file=sys.stderr)
        return 2
    if not Path(source).is_file():
        print(f"Source file was not found: {source}", file=sys.stderr)
        return 2

    try:
        assembler = AssemblyCoordinator(instruction_set)
        result = assembler.assemble(source)
        assembler.save(result, args.output)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Assembler could not complete: {exc}", file=sys.stderr)
        return 2

    print("\n----- SYMBOL REPORT -----")
    print("\n".join(assembler.listing_writer.generate_symbol_report(result)))
    print("\n----- LISTING -----")
    print("\n".join(assembler.listing_writer.generate_listing(result)))
    if result.success:
        print("\n----- OBJECT PROGRAM -----")
        for program in result.object_programs:
            for record in program.records:
                print(record.to_record())
    if result.diagnostics.items:
        print("\n----- MESSAGES -----")
        for diagnostic in result.diagnostics.items:
            print(diagnostic)
    print(f"\nOutput files written to: {Path(args.output).resolve()}")
    return 0 if result.success else 1

if __name__ == "__main__":
    raise SystemExit(main())
