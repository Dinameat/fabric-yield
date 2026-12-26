# FabricYield

**Created by Dina Torabi** — GitHub: [@Dinameat](https://github.com/Dinameat)

> **Attribution:** This project was designed and built by Dina Torabi. If you reuse or adapt the code, please keep this credit and link back to [@Dinameat/fabric-yield](https://github.com/Dinameat/fabric-yield). Released under the [GNU GPL v3.0 or later](LICENSE): modified versions must stay open source under the same license and keep the author's name.

A small, educational Python CLI project that turns a **synthetic** list of pattern pieces into a fabric estimate: how many metres to buy, how much it costs, and how much of the fabric the pieces actually use.

> **Status:** v0.1.0 working. `fabric_yield.py` and 29 unit tests are in place and passing. All data is made up for practice, not a real pattern or real fabric prices. Standard library only, Python 3.9+.

## Why this project
Capsule Mixer chose outfits from a wardrobe; WearLedger looked at what was actually worn. FabricYield goes one step earlier: before anything is cut, how much fabric does a garment need?

It is a small portfolio project for practising data validation, unit conversion, aggregation, rounding rules, tests, and honest documentation — and it sits naturally next to a fashion-tech project that talks about textiles.

## What it does
A command-line program reads the two CSVs and prints a short text report (or JSON with `--json`).

```text
$ python3 fabric_yield.py summary
Garments: 5 | Pattern pieces: 33 | Total fabric area: 8.17 m2
Fabric to buy: 6.5 m | Estimated fabric cost: 147.32 EUR
Most expensive garment: wide-leg trousers — 54.60 EUR (1.3 m of merino suiting wool)
Largest fabric area: wrap dress — 2.31 m2
```

```text
$ python3 fabric_yield.py fabrics
FAB_COTTON (organic cotton poplin): pieces=10, area=1.11 m2, raw=0.811 m, buy=0.9 m, cost=11.61 EUR, util=82.0%
FAB_CREPE (recycled crepe): pieces=10, area=2.31 m2, raw=1.752 m, buy=1.8 m, cost=37.80 EUR, util=88.5%
FAB_DENIM (mid-weight cotton denim): pieces=15, area=1.80 m2, raw=1.364 m, buy=1.4 m, cost=22.96 EUR, util=88.6%
FAB_LINEN (washed linen): pieces=10, area=1.30 m2, raw=1.018 m, buy=1.1 m, cost=20.35 EUR, util=84.1%
FAB_WOOL (merino suiting wool): pieces=8, area=1.66 m2, raw=1.214 m, buy=1.3 m, cost=54.60 EUR, util=84.9%
```

```text
$ python3 fabric_yield.py expensive
1. wide-leg trousers: 54.60 EUR (1.3 m, 1.66 m2)
2. wrap dress: 37.80 EUR (1.8 m, 2.31 m2)
3. utility jacket: 22.96 EUR (1.4 m, 1.80 m2)
4. linen shirt: 20.35 EUR (1.1 m, 1.30 m2)
5. poplin blouse: 11.61 EUR (0.9 m, 1.11 m2)
```

```text
$ python3 fabric_yield.py garment "linen shirt"
linen shirt — 7 pattern pieces (10 cut pieces) | area 1.30 m2 | buy 1.1 m | cost 20.35 EUR
Fabric:
  FAB_LINEN (washed linen): pieces=10, area=1.30 m2, raw=1.018 m, buy=1.1 m, cost=20.35 EUR, util=84.1%
Pieces:
  ls_back  back panel — 34 x 78 cm x 1 = 0.2652 m2 (FAB_LINEN)
  ls_collar  collar — 24 x 42 cm x 2 = 0.2016 m2 (FAB_LINEN)
  ...
```

Commands:
- `summary` — totals, fabric to buy, cost, the most expensive garment and the largest fabric user.
- `fabrics` — per fabric: pieces, area, raw metres, buy metres, cost, utilisation %.
- `garment GARMENT` — one garment's pieces, area, fabric, metres to buy and cost. Quote names with spaces; upper/lower case and extra spaces are ignored.
- `expensive` — garments ranked by fabric cost, highest first.

Flags: `--fabrics PATH`, `--pieces PATH` (defaults: `data/fabrics.csv` and `data/pattern_pieces.csv` next to the script), `--waste 10` (waste percentage, default 10, allowed range 0–100), `--json` (machine-readable output for any command). Flags work before or after the command name.

Exit codes: `0` success, `1` CLI usage error (unknown command, bad flag, non-numeric `--waste`), `2` data/CSV error (message on stderr, starting with `Error:`).

## How the numbers are calculated
- Piece area (m²) = `width_cm × length_cm ÷ 10 000 × quantity`.
- Raw metres for a fabric = `total area of its pieces ÷ roll width in metres × (1 + waste ÷ 100)`.
- Metres to buy = raw metres **rounded up to the next 0.1 m** (you cannot buy 0.81 m of a 0.9 m cut), with a tiny tolerance so floating-point noise like `1.1000000000000003` does not add a spurious 0.1 m.
- Cost = metres to buy × price per metre, rounded to cents half up (0.115 EUR → 0.12 EUR), ignoring binary floating-point noise (tolerance of 9 decimal digits, so a real 0.1249996 EUR still rounds to 0.12).
- Utilisation % = piece area ÷ (metres to buy × roll width) × 100 — the share of the purchased fabric the pieces actually cover.
- Totals are summed from unrounded values and rounded once at the end, so the parts add up to the whole.
- Ties are broken alphabetically (garment name or fabric ID) so output is the same on every run.

## Synthetic dataset
`data/fabrics.csv` (5 invented fabrics)

| Column | Meaning | Example |
|---|---|---|
| `fabric_id` | Short unique ID | `FAB_LINEN` |
| `fabric_name` | Fabric name | `washed linen` |
| `width_cm` | Roll width in centimetres | `140` |
| `price_eur_per_m` | Price per metre in EUR | `18.50` |

`data/pattern_pieces.csv` (33 invented pattern pieces for 5 garments)

| Column | Meaning | Example |
|---|---|---|
| `piece_id` | Short unique ID | `ls_front` |
| `garment` | Garment the piece belongs to | `linen shirt` |
| `piece_name` | Name of the piece | `front panel` |
| `width_cm` | Width of one cut piece in centimetres | `32` |
| `length_cm` | Length of one cut piece in centimetres | `76` |
| `quantity` | How many times this piece is cut | `2` |
| `fabric_id` | Must exist in `fabrics.csv` | `FAB_LINEN` |

The five garments: linen shirt, wide-leg trousers, wrap dress, utility jacket, poplin blouse. See `data/data_dictionary.md` for definitions and validation rules.

## Validation
The program stops with exit code `2` and a clear message on stderr when:
- a file is missing, cannot be opened or read (for example a permissions or I/O error), is not valid UTF-8, has no header, or lacks a required column;
- there are no fabrics or no pattern pieces;
- a row has the wrong number of fields or an empty ID / name / garment;
- a `fabric_id` or `piece_id` is duplicated, or a piece refers to an unknown fabric;
- a width, length or quantity is not a number, is not positive, or quantity is not a whole number;
- a price is not a number or is negative (a price of `0` is allowed, e.g. a free sample);
- `--waste` is outside 0–100 (non-numeric `--waste` is a usage error, exit `1`);
- `garment` names a garment that is not in the data (matching ignores case and stray spaces).

Files saved from Excel with a UTF-8 BOM are read correctly, and extra columns beyond the required ones are ignored.

## Folder layout
```text
fabric-yield/
├── data/
│   ├── fabrics.csv
│   ├── pattern_pieces.csv
│   └── data_dictionary.md
├── tests/
│   └── test_fabric_yield.py
├── .github/workflows/tests.yml
├── fabric_yield.py
├── pyproject.toml
├── README.md
├── LICENSE
├── NOTICE
└── .gitignore
```

## How to run and test
```bash
cd fabric-yield
python3 fabric_yield.py summary
python3 fabric_yield.py fabrics
python3 fabric_yield.py garment "wide-leg trousers"
python3 fabric_yield.py expensive
python3 fabric_yield.py summary --waste 15 --json
python3 -m unittest discover -s tests -v
```
No installation or third-party packages are needed: run `fabric_yield.py` directly with Python 3.9 or newer. `pyproject.toml` is included so it can optionally be installed with `pip install .`, which adds a `fabric-yield` command.

## Limitations
- Flat area ÷ fabric width is an approximation, not a real cutting layout or nesting/marker plan.
- Waste is one percentage for every fabric; in reality it differs by fabric and pattern shape.
- No shrinkage, directionality, matching (plaid/stripes) or seam allowance modelling.
- Each garment is costed on its own fabric quantities; if two garments share a fabric, the buy metres are not merged across them.
- Data is synthetic and small; this is not a costing tool for production.

## Author & License
Created by **Dina Torabi** ([@Dinameat](https://github.com/Dinameat)). Licensed under the [GNU General Public License v3.0 or later](LICENSE) (GPL-3.0-or-later). You may use, modify and share it, including commercially, but any copy or modified version must keep the copyright notice and credit to Dina Torabi, and anything you distribute based on it must stay under the same GPL license with its source code available. You may not claim you wrote it or remove the author's name.
