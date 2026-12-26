# Author: Dina Torabi (https://github.com/Dinameat)
# Copyright (c) 2026 Dina Torabi. Licensed under GPL-3.0-or-later (see LICENSE).
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import fabric_yield as fy

FABRIC_HEADER = "fabric_id,fabric_name,width_cm,price_eur_per_m"
PIECE_HEADER = "piece_id,garment,piece_name,width_cm,length_cm,quantity,fabric_id"


def _write(path: Path, header: str, rows: list[str], *, encoding: str = "utf-8") -> None:
    path.write_text("\n".join([header, *rows]) + "\n", encoding=encoding)


def _run(argv: list[str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = fy.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class FabricYieldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.fabrics_path = self.dir / "fabrics.csv"
        self.pieces_path = self.dir / "pattern_pieces.csv"
        _write(
            self.fabrics_path,
            FABRIC_HEADER,
            [
                "FAB_LINEN,washed linen,140,18.50",
                "FAB_WOOL,merino suiting wool,150,42.00",
                "FAB_FREE,free sample cotton,150,0",
            ],
        )
        # linen shirt: 1 piece of 100 x 140 cm = 1.4 m2 -> raw 1.4/1.4 = 1.0 m, with 10% waste 1.1 m.
        # trousers: 2 pieces of 50 x 150 cm = 1.5 m2 -> raw 1.5/1.5 = 1.0 m, with 10% waste 1.1 m.
        _write(
            self.pieces_path,
            PIECE_HEADER,
            [
                "ls_front,linen shirt,front panel,100,140,1,FAB_LINEN",
                "tr_leg,wide-leg trousers,leg panel,50,150,2,FAB_WOOL",
            ],
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _args(self, *extra: str) -> list[str]:
        return [
            "--fabrics",
            str(self.fabrics_path),
            "--pieces",
            str(self.pieces_path),
            *extra,
        ]

    # --- happy paths -----------------------------------------------------
    def test_summary_text(self) -> None:
        code, out, err = _run(self._args("summary"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("Garments: 2 | Pattern pieces: 2 | Total fabric area: 2.90 m2", out)
        self.assertIn("Fabric to buy: 2.2 m | Estimated fabric cost: 66.55 EUR", out)
        # 1.1 m * 42.00 = 46.20 for trousers vs 1.1 m * 18.50 = 20.35 for the shirt.
        self.assertIn(
            "Most expensive garment: wide-leg trousers — 46.20 EUR "
            "(1.1 m of merino suiting wool)",
            out,
        )
        self.assertIn("Largest fabric area: wide-leg trousers — 1.50 m2", out)

    def test_summary_json(self) -> None:
        code, out, err = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        payload = json.loads(out)
        self.assertEqual(payload["garments"], 2)
        self.assertEqual(payload["pattern_pieces"], 2)
        self.assertEqual(payload["cut_pieces"], 3)
        self.assertEqual(payload["waste_pct"], 10.0)
        self.assertEqual(payload["total_fabric_area_m2"], 2.9)
        self.assertEqual(payload["fabric_to_buy_m"], 2.2)
        self.assertEqual(payload["estimated_fabric_cost_eur"], 66.55)
        top = payload["most_expensive_garment"]
        self.assertEqual(top["garment"], "wide-leg trousers")
        self.assertEqual(top["cost_eur"], 46.2)
        self.assertEqual(top["primary_fabric"]["fabric_id"], "FAB_WOOL")
        self.assertEqual(payload["largest_fabric_area"], {"garment": "wide-leg trousers", "area_m2": 1.5})

    def test_fabrics_command(self) -> None:
        code, out, err = _run(self._args("fabrics", "--json"))
        self.assertEqual(code, 0)
        rows = json.loads(out)
        # FAB_FREE has no pieces, so it is not listed.
        self.assertEqual([r["fabric_id"] for r in rows], ["FAB_LINEN", "FAB_WOOL"])
        linen = rows[0]
        self.assertEqual(linen["cut_pieces"], 1)
        self.assertEqual(linen["area_m2"], 1.4)
        self.assertEqual(linen["raw_metres"], 1.1)
        self.assertEqual(linen["buy_metres"], 1.1)
        self.assertEqual(linen["cost_eur"], 20.35)
        # utilisation = 1.4 / (1.1 * 1.4) * 100 = 90.909...%
        self.assertEqual(linen["utilisation_pct"], 90.91)

        code_t, out_t, _ = _run(self._args("fabrics"))
        self.assertEqual(code_t, 0)
        self.assertIn("FAB_LINEN (washed linen): pieces=1, area=1.40 m2", out_t)

    def test_garment_command_text_and_json(self) -> None:
        code, out, err = _run(self._args("garment", "linen shirt"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("linen shirt — 1 pattern pieces (1 cut pieces) | area 1.40 m2", out)
        self.assertIn("ls_front  front panel — 100 x 140 cm x 1 = 1.4000 m2 (FAB_LINEN)", out)

        code_j, out_j, _ = _run(self._args("garment", "linen shirt", "--json"))
        self.assertEqual(code_j, 0)
        payload = json.loads(out_j)
        self.assertEqual(payload["garment"], "linen shirt")
        self.assertEqual(payload["buy_metres"], 1.1)
        self.assertEqual(payload["cost_eur"], 20.35)
        self.assertEqual(payload["pieces"][0]["piece_id"], "ls_front")

    def test_garment_name_is_case_insensitive(self) -> None:
        code, out, err = _run(self._args("garment", "  Linen SHIRT "))
        self.assertEqual(code, 0, err)
        self.assertIn("linen shirt — 1 pattern pieces", out)

    def test_expensive_ranking(self) -> None:
        code, out, err = _run(self._args("expensive", "--json"))
        self.assertEqual(code, 0)
        ranked = json.loads(out)
        self.assertEqual([r["garment"] for r in ranked], ["wide-leg trousers", "linen shirt"])
        self.assertEqual(ranked[0]["cost_eur"], 46.2)

        code_t, out_t, _ = _run(self._args("expensive"))
        self.assertEqual(code_t, 0)
        self.assertTrue(out_t.startswith("1. wide-leg trousers: 46.20 EUR (1.1 m, 1.50 m2)"))

    def test_waste_changes_buy_metres(self) -> None:
        code, out, _ = _run(self._args("summary", "--waste", "0", "--json"))
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["fabric_to_buy_m"], 2.0)
        self.assertEqual(payload["estimated_fabric_cost_eur"], 60.5)

        # Options also work before the subcommand.
        code_b, out_b, _ = _run(self._args("--waste", "50", "--json", "summary"))
        self.assertEqual(code_b, 0)
        self.assertEqual(json.loads(out_b)["fabric_to_buy_m"], 3.0)

    def test_rounding_up_to_tenth_and_float_noise(self) -> None:
        self.assertEqual(fy.round_up_tenth(1.0), 1.0)
        self.assertEqual(fy.round_up_tenth(1.01), 1.1)
        # 1.1 computed in binary floating point can be 1.1000000000000003; must stay 1.1.
        self.assertEqual(fy.round_up_tenth(0.1 * 11), 1.1)
        self.assertEqual(fy.round_up_tenth(0.7 + 0.4), 1.1)
        self.assertEqual(fy.round_up_tenth(0.0), 0.0)

    def test_money_rounds_half_up(self) -> None:
        # 10 x 10 cm on 100 cm wide cloth = 0.01 m2 -> 0.1 m to buy; 0.1 x 0.15 EUR = 0.015 EUR -> 0.02.
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_CHEAP,cheap trim,100,0.15"])
        _write(self.pieces_path, PIECE_HEADER, ["p1,tiny pouch,front,10,10,1,FAB_CHEAP"])
        code, out, err = _run(self._args("summary", "--waste", "0", "--json"))
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["estimated_fabric_cost_eur"], 0.02)
        self.assertEqual(payload["most_expensive_garment"]["cost_eur"], 0.02)
        # 0.1 x 0.35 EUR = 0.035 EUR -> 0.04 (float noise must not turn it into 0.03).
        self.assertEqual(fy.round_money(0.1 * 0.35), 0.04)
        self.assertEqual(fy.round_money(0.1 * 1.15), 0.12)
        self.assertEqual(fy.round_money(2.675), 2.68)
        # A real value just below half a cent stays down; the noise tolerance is 9 digits.
        self.assertEqual(fy.round_money(0.1249996), 0.12)

    def test_free_fabric_costs_zero(self) -> None:
        _write(
            self.pieces_path,
            PIECE_HEADER,
            ["p1,sample tote,body,100,150,1,FAB_FREE"],
        )
        code, out, _ = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["estimated_fabric_cost_eur"], 0.0)
        self.assertEqual(payload["fabric_to_buy_m"], 1.1)

    def test_ties_are_deterministic(self) -> None:
        # Same cost and area for both garments -> alphabetical by garment name.
        _write(
            self.pieces_path,
            PIECE_HEADER,
            [
                "z_piece,zeta dress,front,100,140,1,FAB_LINEN",
                "a_piece,alpha top,front,100,140,1,FAB_LINEN",
            ],
        )
        code, out, _ = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["most_expensive_garment"]["garment"], "alpha top")
        self.assertEqual(payload["largest_fabric_area"]["garment"], "alpha top")

    def test_bom_and_extra_columns_are_tolerated(self) -> None:
        _write(
            self.fabrics_path,
            FABRIC_HEADER,
            ["FAB_LINEN,washed linen,140,18.50"],
            encoding="utf-8-sig",
        )
        _write(
            self.pieces_path,
            PIECE_HEADER + ",notes",
            ["ls_front,linen shirt,front,100,140,1,FAB_LINEN,ignore me"],
        )
        code, out, err = _run(self._args("summary"))
        self.assertEqual(code, 0, err)
        self.assertIn("Garments: 1", out)

    # --- usage errors (exit code 1) -------------------------------------
    def test_unknown_command_exits_1(self) -> None:
        code, _, err = _run(self._args("unknown_command"))
        self.assertEqual(code, 1)
        self.assertIn("invalid choice", err)

    def test_missing_command_exits_1(self) -> None:
        code, _, _ = _run(self._args())
        self.assertEqual(code, 1)

    def test_non_numeric_waste_is_usage_error(self) -> None:
        code, _, err = _run(self._args("summary", "--waste", "abc"))
        self.assertEqual(code, 1)
        self.assertIn("invalid float value", err)

    def test_help_exits_0(self) -> None:
        code, out, _ = _run(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("summary", out)

    # --- data errors (exit code 2) --------------------------------------
    def _assert_data_error(self, argv_extra: tuple[str, ...], needle: str) -> None:
        code, out, err = _run(self._args(*argv_extra))
        self.assertEqual(code, 2, f"expected data error, got stdout={out!r} stderr={err!r}")
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("Error: "), err)
        self.assertIn(needle, err)

    def test_waste_out_of_range(self) -> None:
        for bad in ("-1", "101", "nan", "inf"):
            with self.subTest(waste=bad):
                self._assert_data_error(("summary", "--waste", bad), "Invalid --waste value")

    def test_missing_files(self) -> None:
        self.fabrics_path.unlink()
        self._assert_data_error(("summary",), "Missing fabrics file")
        self.setUp_fresh()
        self.pieces_path.unlink()
        self._assert_data_error(("summary",), "Missing pattern pieces file")

    def setUp_fresh(self) -> None:
        """Rewrite the default CSVs after a test deleted one."""
        self.tearDown_keep_dir()
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_LINEN,washed linen,140,18.50"])
        _write(
            self.pieces_path,
            PIECE_HEADER,
            ["ls_front,linen shirt,front panel,100,140,1,FAB_LINEN"],
        )

    def tearDown_keep_dir(self) -> None:
        pass

    def test_missing_columns(self) -> None:
        _write(self.fabrics_path, "fabric_id,fabric_name,width_cm", ["FAB_LINEN,washed linen,140"])
        self._assert_data_error(("summary",), "missing required columns: price_eur_per_m")
        self.setUp_fresh()
        _write(self.pieces_path, "piece_id,garment,piece_name", ["p1,linen shirt,front"])
        self._assert_data_error(("summary",), "missing required columns: width_cm, length_cm")

    def test_empty_files(self) -> None:
        self.fabrics_path.write_text("", encoding="utf-8")
        self._assert_data_error(("summary",), "missing CSV header")
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, [])
        self._assert_data_error(("summary",), "no fabrics found")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, [])
        self._assert_data_error(("summary",), "no pattern pieces found")

    def test_duplicate_and_empty_ids(self) -> None:
        _write(
            self.fabrics_path,
            FABRIC_HEADER,
            ["FAB_LINEN,a,140,18.50", "FAB_LINEN,b,140,18.50"],
        )
        self._assert_data_error(("summary",), "duplicate fabric_id 'FAB_LINEN'")
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, [" ,no id,140,18.50"])
        self._assert_data_error(("summary",), "empty fabric_id")
        self.setUp_fresh()
        _write(
            self.pieces_path,
            PIECE_HEADER,
            ["p1,linen shirt,front,100,140,1,FAB_LINEN", "p1,linen shirt,back,100,140,1,FAB_LINEN"],
        )
        self._assert_data_error(("summary",), "duplicate piece_id 'p1'")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, [" ,linen shirt,front,100,140,1,FAB_LINEN"])
        self._assert_data_error(("summary",), "empty piece_id")

    def test_empty_text_fields(self) -> None:
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_LINEN, ,140,18.50"])
        self._assert_data_error(("summary",), "empty fabric_name")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1, ,front,100,140,1,FAB_LINEN"])
        self._assert_data_error(("summary",), "empty garment")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt, ,100,140,1,FAB_LINEN"])
        self._assert_data_error(("summary",), "empty piece_name")

    def test_unknown_fabric_id(self) -> None:
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,100,140,1,NO_SUCH_FABRIC"])
        self._assert_data_error(("summary",), "unknown fabric_id 'NO_SUCH_FABRIC' in piece p1")

    def test_unknown_garment(self) -> None:
        self._assert_data_error(("garment", "hat"), "Unknown garment: 'hat'")

    def test_non_positive_and_non_numeric_numbers(self) -> None:
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_LINEN,linen,0,18.50"])
        self._assert_data_error(("summary",), "width_cm must be positive")
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_LINEN,linen,140,-1"])
        self._assert_data_error(("summary",), "negative price_eur_per_m")
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_LINEN,linen,nan,18.50"])
        self._assert_data_error(("summary",), "invalid width_cm 'nan'")
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_LINEN,linen,140,abc"])
        self._assert_data_error(("summary",), "invalid price_eur_per_m 'abc'")

        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,-5,140,1,FAB_LINEN"])
        self._assert_data_error(("summary",), "width_cm must be positive")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,100,0,1,FAB_LINEN"])
        self._assert_data_error(("summary",), "length_cm must be positive")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,100,140,1.5,FAB_LINEN"])
        self._assert_data_error(("summary",), "quantity must be a positive integer")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,100,140,0,FAB_LINEN"])
        self._assert_data_error(("summary",), "quantity must be a positive integer")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,100,inf,1,FAB_LINEN"])
        self._assert_data_error(("summary",), "invalid length_cm 'inf'")

    def test_unreadable_file_is_a_data_error(self) -> None:
        # An I/O problem must surface as a clean exit-2 error, never a traceback.
        # A directory where a CSV is expected is one way to trigger it.
        self.fabrics_path.unlink()
        self.fabrics_path.mkdir()
        code, out, err = _run(self._args("summary"))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("Error: "), err)
        self.assertIn("fabrics.csv", err)
        self.assertTrue("cannot open file" in err or "cannot read file" in err, err)
        self.fabrics_path.rmdir()
        self.setUp_fresh()
        self.pieces_path.unlink()
        self.pieces_path.mkdir()
        code_p, out_p, err_p = _run(self._args("summary"))
        self.assertEqual(code_p, 2)
        self.assertIn("pattern_pieces.csv", err_p)

    def test_malformed_rows(self) -> None:
        self.setUp_fresh()
        _write(self.fabrics_path, FABRIC_HEADER, ["FAB_LINEN,linen,140"])
        self._assert_data_error(("summary",), "malformed row")
        self.setUp_fresh()
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,100,140,1,FAB_LINEN,extra"])
        self._assert_data_error(("summary",), "malformed row")

    def test_invalid_utf8_is_a_data_error(self) -> None:
        self.fabrics_path.write_bytes(b"fabric_id,fabric_name,width_cm,price_eur_per_m\nFAB_LINEN,\xff\xfe,140,18.50\n")
        self._assert_data_error(("summary",), "not valid UTF-8")

    def test_data_error_wins_over_missing_subcommand_target(self) -> None:
        # Bad data is reported before "unknown garment" because data loads first.
        _write(self.pieces_path, PIECE_HEADER, ["p1,linen shirt,front,100,140,1,GHOST"])
        self._assert_data_error(("garment", "hat"), "unknown fabric_id")


if __name__ == "__main__":
    unittest.main()
