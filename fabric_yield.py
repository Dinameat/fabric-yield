#!/usr/bin/env python3
"""FabricYield: educational CLI for synthetic fabric estimates from pattern pieces.

Reads a synthetic fabric list (width, price per metre) and a synthetic pattern
piece list, then estimates fabric to buy, cost, and utilisation. Standard
library only.

Author: Dina Torabi (https://github.com/Dinameat)
Copyright (c) 2026 Dina Torabi. Licensed under GPL-3.0-or-later (see LICENSE).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, NoReturn

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_DATA_ERROR = 2

FABRIC_COLUMNS = ("fabric_id", "fabric_name", "width_cm", "price_eur_per_m")
PIECE_COLUMNS = (
    "piece_id",
    "garment",
    "piece_name",
    "width_cm",
    "length_cm",
    "quantity",
    "fabric_id",
)
DEFAULT_WASTE_PCT = 10.0
CM2_PER_M2 = 10_000.0


class YieldDataError(Exception):
    """Raised when input CSVs or option values break the documented rules (exit code 2)."""


class YieldArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that uses the documented usage exit code (1, not argparse's 2)."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


@dataclass(frozen=True)
class Fabric:
    fabric_id: str
    fabric_name: str
    width_cm: float
    price_eur_per_m: float

    @property
    def roll_width_m(self) -> float:
        return self.width_cm / 100.0


@dataclass(frozen=True)
class PatternPiece:
    piece_id: str
    garment: str
    piece_name: str
    width_cm: float
    length_cm: float
    quantity: int
    fabric_id: str

    @property
    def area_m2(self) -> float:
        return self.width_cm * self.length_cm * self.quantity / CM2_PER_M2


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
def _parse_finite_float(raw: str, field: str, context: str) -> float:
    value = raw.strip()
    try:
        number = float(value)
    except ValueError as exc:
        raise YieldDataError(f"{context}: invalid {field} {raw!r}") from exc
    if not math.isfinite(number):
        raise YieldDataError(f"{context}: invalid {field} {raw!r}")
    return number


def _parse_positive_float(raw: str, field: str, context: str) -> float:
    number = _parse_finite_float(raw, field, context)
    if number <= 0:
        raise YieldDataError(f"{context}: {field} must be positive, got {raw.strip()!r}")
    return number


def _parse_non_negative_float(raw: str, field: str, context: str) -> float:
    number = _parse_finite_float(raw, field, context)
    if number < 0:
        raise YieldDataError(f"{context}: negative {field} {raw.strip()!r}")
    return number


def _parse_positive_int(raw: str, field: str, context: str) -> int:
    text = raw.strip()
    if not text or "_" in text:
        raise YieldDataError(f"{context}: {field} must be a positive integer, got {raw!r}")
    try:
        number = int(text)
    except ValueError as exc:
        raise YieldDataError(
            f"{context}: {field} must be a positive integer, got {raw!r}"
        ) from exc
    if number <= 0:
        raise YieldDataError(f"{context}: {field} must be a positive integer, got {raw!r}")
    return number


def validate_waste_pct(waste_pct: float) -> float:
    if not math.isfinite(waste_pct) or waste_pct < 0 or waste_pct > 100:
        raise YieldDataError(
            f"Invalid --waste value: {waste_pct!r} (must be a number between 0 and 100)"
        )
    return waste_pct


def round_up_tenth(value: float) -> float:
    """Round a non-negative metre value up to the next 0.1 m."""
    return math.ceil(value * 10.0 - 1e-9) / 10.0


def round_money(value: float) -> float:
    """Round EUR to cents, half up (0.115 -> 0.12), ignoring binary float noise.

    round(value, 9) first turns 0.1 * 0.35 = 0.034999999999999996 into 0.035,
    while leaving a genuine value such as 0.1249996 below half a cent.
    """
    return float(Decimal(str(round(value, 9))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# --------------------------------------------------------------------------- #
# CSV loading and validation
# --------------------------------------------------------------------------- #
def _open_csv(path: Path, label: str):
    if not path.exists():
        raise YieldDataError(f"Missing {label} file: {path}")
    try:
        return path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise YieldDataError(f"{path}: cannot open file ({exc})") from exc


def _validate_columns(fieldnames: list[str] | None, expected: tuple[str, ...], path: Path) -> None:
    if not fieldnames:
        raise YieldDataError(f"{path}: missing CSV header")
    missing = [col for col in expected if col not in fieldnames]
    if missing:
        raise YieldDataError(f"{path}: missing required columns: {', '.join(missing)}")


def _check_row_shape(row: dict[Any, Any], expected: tuple[str, ...], context: str) -> None:
    if None in row or any(v is None for v in row.values()):
        raise YieldDataError(
            f"{context}: malformed row (expected {len(expected)} columns: {', '.join(expected)})"
        )


def load_fabrics(path: Path) -> dict[str, Fabric]:
    fabrics: dict[str, Fabric] = {}
    try:
        with _open_csv(path, "fabrics") as handle:
            reader = csv.DictReader(handle)
            _validate_columns(reader.fieldnames, FABRIC_COLUMNS, path)
            for row_num, row in enumerate(reader, start=2):
                context = f"{path}:{row_num}"
                _check_row_shape(row, FABRIC_COLUMNS, context)

                fabric_id = row["fabric_id"].strip()
                if not fabric_id:
                    raise YieldDataError(f"{context}: empty fabric_id")
                if fabric_id in fabrics:
                    raise YieldDataError(f"{context}: duplicate fabric_id {fabric_id!r}")

                fabric_name = row["fabric_name"].strip()
                if not fabric_name:
                    raise YieldDataError(f"{context}: empty fabric_name for {fabric_id}")

                width_cm = _parse_positive_float(row["width_cm"], "width_cm", context)
                price = _parse_non_negative_float(
                    row["price_eur_per_m"], "price_eur_per_m", context
                )
                fabrics[fabric_id] = Fabric(
                    fabric_id=fabric_id,
                    fabric_name=fabric_name,
                    width_cm=width_cm,
                    price_eur_per_m=price,
                )
    except UnicodeDecodeError as exc:
        raise YieldDataError(f"{path}: file is not valid UTF-8 ({exc})") from exc
    except csv.Error as exc:
        raise YieldDataError(f"{path}: CSV error ({exc})") from exc
    except OSError as exc:
        raise YieldDataError(f"{path}: cannot read file ({exc})") from exc

    if not fabrics:
        raise YieldDataError(f"{path}: no fabrics found")
    return fabrics


def load_pieces(path: Path, fabrics: dict[str, Fabric]) -> list[PatternPiece]:
    pieces: list[PatternPiece] = []
    seen_piece_ids: set[str] = set()
    try:
        with _open_csv(path, "pattern pieces") as handle:
            reader = csv.DictReader(handle)
            _validate_columns(reader.fieldnames, PIECE_COLUMNS, path)
            for row_num, row in enumerate(reader, start=2):
                context = f"{path}:{row_num}"
                _check_row_shape(row, PIECE_COLUMNS, context)

                piece_id = row["piece_id"].strip()
                if not piece_id:
                    raise YieldDataError(f"{context}: empty piece_id")
                if piece_id in seen_piece_ids:
                    raise YieldDataError(f"{context}: duplicate piece_id {piece_id!r}")

                garment = row["garment"].strip()
                if not garment:
                    raise YieldDataError(f"{context}: empty garment for piece {piece_id}")

                piece_name = row["piece_name"].strip()
                if not piece_name:
                    raise YieldDataError(f"{context}: empty piece_name for piece {piece_id}")

                fabric_id = row["fabric_id"].strip()
                if fabric_id not in fabrics:
                    raise YieldDataError(
                        f"{context}: unknown fabric_id {fabric_id!r} in piece {piece_id}"
                    )

                width_cm = _parse_positive_float(row["width_cm"], "width_cm", context)
                length_cm = _parse_positive_float(row["length_cm"], "length_cm", context)
                quantity = _parse_positive_int(row["quantity"], "quantity", context)

                seen_piece_ids.add(piece_id)
                pieces.append(
                    PatternPiece(
                        piece_id=piece_id,
                        garment=garment,
                        piece_name=piece_name,
                        width_cm=width_cm,
                        length_cm=length_cm,
                        quantity=quantity,
                        fabric_id=fabric_id,
                    )
                )
    except UnicodeDecodeError as exc:
        raise YieldDataError(f"{path}: file is not valid UTF-8 ({exc})") from exc
    except csv.Error as exc:
        raise YieldDataError(f"{path}: CSV error ({exc})") from exc
    except OSError as exc:
        raise YieldDataError(f"{path}: cannot read file ({exc})") from exc

    if not pieces:
        raise YieldDataError(f"{path}: no pattern pieces found")
    return pieces


# --------------------------------------------------------------------------- #
# Calculations
# --------------------------------------------------------------------------- #
def _fabric_usage(fabric: Fabric, area_m2: float, waste_pct: float) -> dict[str, float]:
    """Flat approximation of metres needed for one fabric.

    raw_metres already includes the flat waste percentage, as data_dictionary.md
    defines it: area / roll width x (1 + waste / 100). buy_metres is that value
    rounded up to the next 0.1 m, and cost uses buy_metres.
    """
    factor = 1.0 + waste_pct / 100.0
    raw_metres = area_m2 / fabric.roll_width_m * factor
    buy_metres = round_up_tenth(raw_metres)
    cost_eur = buy_metres * fabric.price_eur_per_m
    bought_area_m2 = buy_metres * fabric.roll_width_m
    utilisation_pct = (area_m2 / bought_area_m2 * 100.0) if bought_area_m2 > 0 else 0.0
    return {
        "area_m2": area_m2,
        "raw_metres": raw_metres,
        "buy_metres": buy_metres,
        "cost_eur": cost_eur,
        "utilisation_pct": utilisation_pct,
    }


def _fabric_rows(
    fabrics: dict[str, Fabric], pieces: list[PatternPiece], waste_pct: float
) -> list[dict[str, Any]]:
    """Unrounded per-fabric usage, sorted by fabric_id. Fabrics with no pieces are skipped."""
    by_fabric: dict[str, list[PatternPiece]] = defaultdict(list)
    for piece in pieces:
        by_fabric[piece.fabric_id].append(piece)

    rows: list[dict[str, Any]] = []
    for fabric_id in sorted(fabrics):
        f_pieces = by_fabric.get(fabric_id)
        if not f_pieces:
            continue
        fabric = fabrics[fabric_id]
        area_m2 = math.fsum(piece.area_m2 for piece in f_pieces)
        usage = _fabric_usage(fabric, area_m2, waste_pct)
        rows.append(
            {
                "fabric": fabric,
                "cut_pieces": sum(piece.quantity for piece in f_pieces),
                **usage,
            }
        )
    return rows


def _garment_rows(
    fabrics: dict[str, Fabric], pieces: list[PatternPiece], waste_pct: float
) -> list[dict[str, Any]]:
    """Unrounded per-garment usage, sorted by garment name."""
    by_garment: dict[str, list[PatternPiece]] = defaultdict(list)
    for piece in pieces:
        by_garment[piece.garment].append(piece)

    rows: list[dict[str, Any]] = []
    for garment in sorted(by_garment):
        g_pieces = by_garment[garment]
        by_fabric: dict[str, list[PatternPiece]] = defaultdict(list)
        for piece in g_pieces:
            by_fabric[piece.fabric_id].append(piece)

        fabric_rows: list[dict[str, Any]] = []
        for fabric_id in sorted(by_fabric):
            f_pieces = by_fabric[fabric_id]
            fabric = fabrics[fabric_id]
            area_m2 = math.fsum(piece.area_m2 for piece in f_pieces)
            usage = _fabric_usage(fabric, area_m2, waste_pct)
            fabric_rows.append(
                {
                    "fabric": fabric,
                    "cut_pieces": sum(piece.quantity for piece in f_pieces),
                    **usage,
                }
            )

        primary = sorted(
            fabric_rows, key=lambda r: (-r["cost_eur"], r["fabric"].fabric_id)
        )[0]
        rows.append(
            {
                "garment": garment,
                "pattern_pieces": len(g_pieces),
                "cut_pieces": sum(piece.quantity for piece in g_pieces),
                "area_m2": math.fsum(r["area_m2"] for r in fabric_rows),
                "buy_metres": math.fsum(r["buy_metres"] for r in fabric_rows),
                "cost_eur": math.fsum(r["cost_eur"] for r in fabric_rows),
                "primary_fabric": primary,
                "fabrics": fabric_rows,
                "pieces": sorted(g_pieces, key=lambda p: p.piece_id),
            }
        )
    return rows


# --------------------------------------------------------------------------- #
# Report builders (JSON-ready, rounded once at the end)
# --------------------------------------------------------------------------- #
def _round_fabric_row(row: dict[str, Any]) -> dict[str, Any]:
    fabric: Fabric = row["fabric"]
    return {
        "fabric_id": fabric.fabric_id,
        "fabric_name": fabric.fabric_name,
        "cut_pieces": row["cut_pieces"],
        "area_m2": round(row["area_m2"], 4),
        "raw_metres": round(row["raw_metres"], 4),
        "buy_metres": round(row["buy_metres"], 1),
        "cost_eur": round_money(row["cost_eur"]),
        "utilisation_pct": round(row["utilisation_pct"], 2),
    }


def build_summary(
    fabrics: dict[str, Fabric], pieces: list[PatternPiece], waste_pct: float
) -> dict[str, Any]:
    fabric_rows = _fabric_rows(fabrics, pieces, waste_pct)
    garment_rows = _garment_rows(fabrics, pieces, waste_pct)

    total_area_m2 = math.fsum(r["area_m2"] for r in fabric_rows)
    total_buy_m = math.fsum(r["buy_metres"] for r in fabric_rows)
    total_cost_eur = math.fsum(r["cost_eur"] for r in fabric_rows)

    most_expensive = sorted(garment_rows, key=lambda g: (-g["cost_eur"], g["garment"]))[0]
    largest_area = sorted(garment_rows, key=lambda g: (-g["area_m2"], g["garment"]))[0]
    primary = most_expensive["primary_fabric"]

    return {
        "garments": len(garment_rows),
        "pattern_pieces": len(pieces),
        "cut_pieces": sum(piece.quantity for piece in pieces),
        "waste_pct": waste_pct,
        "total_fabric_area_m2": round(total_area_m2, 2),
        "fabric_to_buy_m": round(total_buy_m, 2),
        "estimated_fabric_cost_eur": round_money(total_cost_eur),
        "most_expensive_garment": {
            "garment": most_expensive["garment"],
            "cost_eur": round_money(most_expensive["cost_eur"]),
            "buy_metres": round(most_expensive["buy_metres"], 2),
            "primary_fabric": {
                "fabric_id": primary["fabric"].fabric_id,
                "fabric_name": primary["fabric"].fabric_name,
                "buy_metres": round(primary["buy_metres"], 1),
                "cost_eur": round_money(primary["cost_eur"]),
            },
        },
        "largest_fabric_area": {
            "garment": largest_area["garment"],
            "area_m2": round(largest_area["area_m2"], 2),
        },
    }


def build_fabrics(
    fabrics: dict[str, Fabric], pieces: list[PatternPiece], waste_pct: float
) -> list[dict[str, Any]]:
    return [_round_fabric_row(row) for row in _fabric_rows(fabrics, pieces, waste_pct)]


def build_garment_report(
    fabrics: dict[str, Fabric], pieces: list[PatternPiece], waste_pct: float, garment: str
) -> dict[str, Any]:
    rows = {row["garment"]: row for row in _garment_rows(fabrics, pieces, waste_pct)}
    # Match case-insensitively and ignore stray spaces, e.g. "  Linen Shirt ".
    by_key = {name.strip().lower(): name for name in rows}
    key = garment.strip().lower()
    if key not in by_key:
        available = ", ".join(sorted(rows))
        raise YieldDataError(f"Unknown garment: {garment!r} (available: {available})")
    row = rows[by_key[key]]
    primary = row["primary_fabric"]
    return {
        "garment": row["garment"],
        "pattern_pieces": row["pattern_pieces"],
        "cut_pieces": row["cut_pieces"],
        "area_m2": round(row["area_m2"], 4),
        "buy_metres": round(row["buy_metres"], 1),
        "cost_eur": round_money(row["cost_eur"]),
        "primary_fabric": {
            "fabric_id": primary["fabric"].fabric_id,
            "fabric_name": primary["fabric"].fabric_name,
            "buy_metres": round(primary["buy_metres"], 1),
            "cost_eur": round_money(primary["cost_eur"]),
        },
        "fabrics": [_round_fabric_row(fr) for fr in row["fabrics"]],
        "pieces": [
            {
                "piece_id": p.piece_id,
                "piece_name": p.piece_name,
                "width_cm": p.width_cm,
                "length_cm": p.length_cm,
                "quantity": p.quantity,
                "fabric_id": p.fabric_id,
                "area_m2": round(p.area_m2, 4),
            }
            for p in row["pieces"]
        ],
    }


def build_expensive(
    fabrics: dict[str, Fabric], pieces: list[PatternPiece], waste_pct: float
) -> list[dict[str, Any]]:
    rows = sorted(
        _garment_rows(fabrics, pieces, waste_pct),
        key=lambda g: (-g["cost_eur"], g["garment"]),
    )
    return [
        {
            "garment": row["garment"],
            "pattern_pieces": row["pattern_pieces"],
            "cut_pieces": row["cut_pieces"],
            "area_m2": round(row["area_m2"], 2),
            "buy_metres": round(row["buy_metres"], 1),
            "cost_eur": round_money(row["cost_eur"]),
        }
        for row in rows
    ]


# --------------------------------------------------------------------------- #
# Text rendering
# --------------------------------------------------------------------------- #
def _num(value: float) -> str:
    """Format a measurement without a pointless trailing .0 (32.0 -> 32, 32.5 -> 32.5)."""
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _fabric_line(row: dict[str, Any]) -> str:
    return (
        f"{row['fabric_id']} ({row['fabric_name']}): "
        f"pieces={row['cut_pieces']}, area={row['area_m2']:.2f} m2, "
        f"raw={row['raw_metres']:.3f} m, buy={row['buy_metres']:.1f} m, "
        f"cost={row['cost_eur']:.2f} EUR, util={row['utilisation_pct']:.1f}%"
    )


def render_text(command: str, payload: Any) -> str:
    if command == "summary":
        top = payload["most_expensive_garment"]
        primary = top["primary_fabric"]
        largest = payload["largest_fabric_area"]
        lines = [
            f"Garments: {payload['garments']} | Pattern pieces: {payload['pattern_pieces']} "
            f"| Total fabric area: {payload['total_fabric_area_m2']:.2f} m2",
            f"Fabric to buy: {payload['fabric_to_buy_m']:.1f} m "
            f"| Estimated fabric cost: {payload['estimated_fabric_cost_eur']:.2f} EUR",
            f"Most expensive garment: {top['garment']} — {top['cost_eur']:.2f} EUR "
            f"({primary['buy_metres']:.1f} m of {primary['fabric_name']})",
            f"Largest fabric area: {largest['garment']} — {largest['area_m2']:.2f} m2",
        ]
        return "\n".join(lines)

    if command == "fabrics":
        if not payload:
            return "No fabrics used."
        return "\n".join(_fabric_line(row) for row in payload)

    if command == "garment":
        lines = [
            f"{payload['garment']} — {payload['pattern_pieces']} pattern pieces "
            f"({payload['cut_pieces']} cut pieces) | area {payload['area_m2']:.2f} m2 "
            f"| buy {payload['buy_metres']:.1f} m | cost {payload['cost_eur']:.2f} EUR",
            "Fabric:",
        ]
        for row in payload["fabrics"]:
            lines.append("  " + _fabric_line(row))
        lines.append("Pieces:")
        for p in payload["pieces"]:
            lines.append(
                f"  {p['piece_id']}  {p['piece_name']} — "
                f"{_num(p['width_cm'])} x {_num(p['length_cm'])} cm x {p['quantity']} "
                f"= {p['area_m2']:.4f} m2 ({p['fabric_id']})"
            )
        return "\n".join(lines)

    if command == "expensive":
        if not payload:
            return "No garments."
        return "\n".join(
            f"{rank}. {row['garment']}: {row['cost_eur']:.2f} EUR "
            f"({row['buy_metres']:.1f} m, {row['area_m2']:.2f} m2)"
            for rank, row in enumerate(payload, start=1)
        )

    raise ValueError(f"Unknown command: {command}")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _add_common_options(
    parser: argparse.ArgumentParser, default_dir: Path, *, top_level: bool
) -> None:
    """Add --fabrics/--pieces/--waste/--json so they work before or after the subcommand."""
    hidden_default = argparse.SUPPRESS
    parser.add_argument(
        "--fabrics",
        type=Path,
        default=default_dir / "data" / "fabrics.csv" if top_level else hidden_default,
        help="Path to fabrics.csv",
    )
    parser.add_argument(
        "--pieces",
        type=Path,
        default=default_dir / "data" / "pattern_pieces.csv" if top_level else hidden_default,
        help="Path to pattern_pieces.csv",
    )
    parser.add_argument(
        "--waste",
        type=float,
        default=DEFAULT_WASTE_PCT if top_level else hidden_default,
        help="Flat waste percentage, 0 to 100 (default: 10)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        default=False if top_level else hidden_default,
        help="Output machine-readable JSON",
    )


def build_parser(default_dir: Path) -> argparse.ArgumentParser:
    parser = YieldArgumentParser(
        prog="fabric_yield.py",
        description="Estimate fabric to buy and fabric cost from synthetic pattern pieces.",
    )
    _add_common_options(parser, default_dir, top_level=True)

    common = argparse.ArgumentParser(add_help=False)
    _add_common_options(common, default_dir, top_level=False)

    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser(
        "summary", parents=[common], help="Totals, fabric to buy, cost, top garments"
    )
    subparsers.add_parser("fabrics", parents=[common], help="Per-fabric breakdown")
    garment_parser = subparsers.add_parser(
        "garment", parents=[common], help="One garment: pieces, fabric, metres, cost"
    )
    garment_parser.add_argument("garment", help="Garment name, e.g. \"linen shirt\"")
    subparsers.add_parser(
        "expensive", parents=[common], help="Garments ranked by fabric cost, highest first"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    script_dir = Path(__file__).resolve().parent
    parser = build_parser(script_dir)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help (0) or usage error (1, set by YieldArgumentParser)
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE

    try:
        waste_pct = validate_waste_pct(args.waste)
        fabrics = load_fabrics(args.fabrics)
        pieces = load_pieces(args.pieces, fabrics)

        if args.command == "summary":
            payload: Any = build_summary(fabrics, pieces, waste_pct)
        elif args.command == "fabrics":
            payload = build_fabrics(fabrics, pieces, waste_pct)
        elif args.command == "garment":
            payload = build_garment_report(fabrics, pieces, waste_pct, args.garment)
        elif args.command == "expensive":
            payload = build_expensive(fabrics, pieces, waste_pct)
        else:
            return EXIT_USAGE
    except YieldDataError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_DATA_ERROR

    if args.as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(render_text(args.command, payload))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
