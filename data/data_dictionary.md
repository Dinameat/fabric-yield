# FabricYield — data dictionary (synthetic data)

All rows in both CSVs are invented for practice. They are not measurements from a real pattern or real fabric prices.

## `data/fabrics.csv` — 5 synthetic fabrics

| Column | Type | Meaning | Example |
|---|---|---|---|
| `fabric_id` | text, unique | Short ID used by the pieces file | `FAB_LINEN` |
| `fabric_name` | text | Human-readable fabric name | `washed linen` |
| `width_cm` | number > 0 | Fabric roll width in centimetres | `140` |
| `price_eur_per_m` | number ≥ 0 | Price of one metre of this fabric in EUR | `18.50` |

## `data/pattern_pieces.csv` — 33 synthetic pattern pieces for 5 garments

| Column | Type | Meaning | Example |
|---|---|---|---|
| `piece_id` | text, unique | Short ID for the pattern piece row | `ls_front` |
| `garment` | text | Garment the piece belongs to | `linen shirt` |
| `piece_name` | text | Name of the piece | `front panel` |
| `width_cm` | number > 0 | Width of one cut piece in centimetres | `32` |
| `length_cm` | number > 0 | Length of one cut piece in centimetres | `76` |
| `quantity` | integer ≥ 1 | How many times this piece is cut | `2` |
| `fabric_id` | text, must exist in `fabrics.csv` | Fabric this piece is cut from | `FAB_LINEN` |

## Definitions used by the program

- **Piece area (cm²):** `width_cm × length_cm × quantity`.
- **Total fabric area (m²):** sum of all piece areas ÷ 10,000.
- **Raw length (m):** total piece area (m²) ÷ (fabric width in m) × (1 + waste % ÷ 100). The default waste is 10% and is a single explicit assumption, not a layout optimisation.
- **Buy length (m):** raw length rounded up to the next 0.1 m.
- **Fabric cost (EUR):** buy length × price per metre.
- **Fabric utilisation (%):** total piece area (m²) ÷ (buy length × fabric width in m) × 100.
- **What this is not:** not a marker/nesting layout, not a cutting simulation, no shrinkage or directional-nap modelling beyond the flat waste percentage.

## Validation errors (exit code 2)

- Missing file or missing column.
- Empty `fabric_id`, `fabric_name`, `piece_id`, `garment`, `piece_name`.
- Duplicate `fabric_id` or `piece_id`.
- Unknown `fabric_id` in the pieces file.
- Non-positive width, length or quantity; negative price; non-numeric values.
- Negative waste percentage or waste above 100%.
