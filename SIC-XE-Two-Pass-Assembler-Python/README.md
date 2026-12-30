# SIC / SIC-XE Two-Pass Assembler (Python)

A modular Python 3.10+ implementation of a two-pass SIC and SIC/XE assembler. The project keeps the same logical pipeline and responsibilities as the original C# application, with Python-oriented package and module names.

## Run

No third-party packages are required.

```bash
python run.py                         # interactive selection
python run.py 1 Input/strcpy.asm      # SIC
python run.py 2 Input/sum.asm         # SIC/XE
python run.py sicxe Input/csect.asm   # SIC/XE, named option
```

Generated files are written to `Output/` by default:

- `output.lst` — source listing with addresses and generated object code
- `symbols.txt` — symbol, literal, and program-block reports
- `output.obj` — object program records (written only when assembly succeeds)

Use `--output path/to/folder` to select another output directory.

## Project layout

```text
SIC-XE-Two-Pass-Assembler-Python/
├── run.py                         CLI entry point
├── Data/InstructionSets/           SIC.json and SICXE.json
├── Input/                          sample assembly programs
├── Output/                         generated files
├── domain/                         data models and object-record types
├── contracts/                      structural module contracts (Protocols)
├── catalogs/                       opcode, directive, register, symbol,
│                                   literal, and program-block catalogs
├── engine/                         parser, expression evaluator, both passes,
│                                   SIC/SIC-XE encoders, and coordinator
├── services/                       file access, listing, and object writer
└── tests/                           automated regression tests
```

The former `Core`, `Models`, `Interfaces`, and `Tables` responsibilities are retained in `engine`, `domain`, `contracts`, and `catalogs`; class and module names use Python conventions. The documentation folder and obsolete .NET project/solution files are not included.

## Implemented assembler features

| Feature | SIC | SIC/XE |
|---|:---:|:---:|
| `START`, `END`, `BYTE`, `WORD`, `RESB`, `RESW` | Yes | Yes |
| `EQU` and arithmetic expressions | Yes | Yes |
| Relocatable and absolute expression checking | Yes | Yes |
| Character and hexadecimal constants (`C'..'`, `X'..'`) | Yes | Yes |
| Literals (`=C'..'`, `=X'..'`), `LTORG`, end-of-section literal pools | Yes | Yes |
| Program blocks (`USE`) | Yes | Yes |
| Indexed addressing (`,X`) | Yes | Yes |
| Instruction formats 1, 2, 3, and 4 | — | Yes |
| Immediate (`#`) and indirect (`@`) addressing | — | Yes |
| PC-relative and base-relative addressing (`BASE`, `NOBASE`) | — | Yes |
| Control sections (`CSECT`) | — | Yes |
| External definitions/references (`EXTDEF`, `EXTREF`) | — | Yes |
| Modification records (`M`) for relocatable fields | — | Yes |
| H, D, R, T, M, and E object records | — | Yes |
| Listing, symbol, literal, and block reports | Yes | Yes |

Unsupported or invalid operands are reported through the diagnostic collection; the assembler does not write an object program when errors are present. `ORG` is not implemented.

## Two-pass flow

1. Load the selected JSON opcode catalog.
2. Parse source text into structured statements, preserving comments and source line numbers.
3. Pass 1 builds each control section, calculates instruction/data sizes, fills symbols, literals, and program blocks, then assigns final addresses.
4. The expression evaluator tracks absolute, local-relative, external, and deferred relocation information.
5. Pass 2 generates instruction/data bytes, applies PC/base displacement selection, and collects modification records.
6. The object writer emits one H/D/R/T/M/E record sequence per control section. The listing writer produces the human-readable listing and table reports.

## Input conventions

- One statement per line: `[label] operation [operand] [ . comment ]`.
- A line beginning with `.` is a comment.
- Operations are case-insensitive. A leading `+` requests format 4.
- `START` operands are hexadecimal; `RESB`, `RESW`, `WORD`, and numeric immediates are decimal.
- Spaces around expression operators and commas are accepted.
- Straight and common curly apostrophes are accepted in constants.
- `C'...'` values are ASCII byte sequences. `X'...'` requires an even number of hexadecimal digits.

## Validation

Run the included regression checks with:

```bash
python -m unittest discover -s tests -v
```
