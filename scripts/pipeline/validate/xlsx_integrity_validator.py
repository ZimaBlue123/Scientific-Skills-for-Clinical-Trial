#!/usr/bin/env python3
"""Excel (.xlsx) integrity validator.

Checks workbooks for:
  - Formula evaluation error tokens (#REF!, #NAME?, #VALUE!, #N/A, #DIV/0!, #NUM!, #NULL!)
  - Broken data-validation formulas referencing #REF!
  - Optional Excel COM full recalculation (``CalculateFullRebuild``) on a temp copy

Usage:
    python scripts/pipeline/validate/xlsx_integrity_validator.py <file_or_dir> [--recalc-com] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from openpyxl import load_workbook

ERROR_TOKENS: frozenset[str] = frozenset(
    {"#REF!", "#NAME?", "#VALUE!", "#N/A", "#DIV/0!", "#NUM!", "#NULL!"}
)


@dataclass
class XlsxIssue:
    issue_type: str
    sheet: str
    location: str
    detail: str


@dataclass
class XlsxIntegrityResult:
    filepath: str
    filename: str
    is_valid: bool
    formula_count: int = 0
    comment_count: int = 0
    issues: list[XlsxIssue] = field(default_factory=list)


def _recalc_to_copy(src: Path, dst: Path) -> None:
    """Copy ``src`` to ``dst`` and run Excel COM ``CalculateFullRebuild()``."""
    import win32com.client  # type: ignore[import-not-found]

    shutil.copy2(src, dst)
    excel = win32com.client.DispatchEx("Excel.Application")
    excel.Visible = False
    excel.DisplayAlerts = False
    wb = None
    try:
        wb = excel.Workbooks.Open(str(dst.resolve()))
        excel.CalculateFullRebuild()
        wb.Save()
    finally:
        if wb is not None:
            wb.Close(SaveChanges=False)
        excel.Quit()


def _scan_workbook(target: Path, original: Path) -> XlsxIntegrityResult:
    result = XlsxIntegrityResult(
        filepath=str(original),
        filename=original.name,
        is_valid=True,
    )
    wb_formulas = None
    wb_values = None
    try:
        wb_formulas = load_workbook(str(target), data_only=False)
        wb_values = load_workbook(str(target), data_only=True)

        for sheet_name in wb_formulas.sheetnames:
            ws_f = wb_formulas[sheet_name]
            ws_v = wb_values[sheet_name]

            for row in ws_f.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        result.formula_count += 1
                    if cell.comment is not None:
                        result.comment_count += 1

            for row in ws_v.iter_rows():
                for cell in row:
                    val = cell.value
                    if isinstance(val, str) and val.strip() in ERROR_TOKENS:
                        result.issues.append(
                            XlsxIssue(
                                issue_type="formula_error",
                                sheet=sheet_name,
                                location=cell.coordinate,
                                detail=val.strip(),
                            )
                        )

            for dv in ws_f.data_validations.dataValidation:
                for attr in ("formula1", "formula2"):
                    f_val = getattr(dv, attr, None)
                    if isinstance(f_val, str) and "#REF!" in f_val:
                        result.issues.append(
                            XlsxIssue(
                                issue_type="broken_data_validation",
                                sheet=sheet_name,
                                location=str(dv.sqref),
                                detail=f"{attr}={f_val}",
                            )
                        )
    except Exception as exc:
        result.issues.append(
            XlsxIssue(
                issue_type="open_error",
                sheet="",
                location="",
                detail=f"Cannot inspect workbook: {exc}",
            )
        )
    finally:
        if wb_formulas is not None:
            wb_formulas.close()
        if wb_values is not None:
            wb_values.close()

    result.is_valid = len(result.issues) == 0
    return result


def check_xlsx_integrity(
    filepath: Path | str,
    recalc_via_com: bool = False,
) -> XlsxIntegrityResult:
    """Validate an ``.xlsx`` workbook for formula errors and broken data validations."""
    path = Path(filepath)
    if not path.is_file():
        return XlsxIntegrityResult(
            filepath=str(path),
            filename=path.name,
            is_valid=False,
            issues=[XlsxIssue("not_found", "", "", f"File not found: {path}")],
        )

    if recalc_via_com:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_copy = Path(tmpdir) / path.name
            try:
                _recalc_to_copy(path, tmp_copy)
            except Exception as exc:
                return XlsxIntegrityResult(
                    filepath=str(path),
                    filename=path.name,
                    is_valid=False,
                    issues=[XlsxIssue("com_error", "", "", f"Excel COM recalc failed: {exc}")],
                )
            return _scan_workbook(tmp_copy, path)

    return _scan_workbook(path, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate .xlsx workbooks for formula/DV errors.")
    parser.add_argument("target", help="Workbook file or folder to check")
    parser.add_argument(
        "--recalc-com",
        action="store_true",
        help="Recalculate formulas on a temp copy via Excel COM (Windows only).",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.exists():
        print(f"ERROR: path not found: {target}", file=sys.stderr)
        return 1

    files: list[Path] = []
    if target.is_file():
        files.append(target)
    else:
        for root, _dirs, fnames in os.walk(target):
            for fn in sorted(fnames):
                if fn.lower().endswith(".xlsx") and not fn.startswith("~$"):
                    files.append(Path(root) / fn)

    if not files:
        print("No .xlsx files found.", file=sys.stderr)
        return 1

    results = [check_xlsx_integrity(f, recalc_via_com=args.recalc_com) for f in files]
    if args.json:
        print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
    else:
        for r in results:
            status = "PASS" if r.is_valid else "FAIL"
            print(
                f"[{status}] {r.filename} "
                f"(formulas={r.formula_count}, comments={r.comment_count}, issues={len(r.issues)})"
            )
            for issue in r.issues:
                print(f"  - [{issue.issue_type}] {issue.sheet}!{issue.location}: {issue.detail}")

    return 0 if all(r.is_valid for r in results) else 1


__all__ = ["XlsxIssue", "XlsxIntegrityResult", "ERROR_TOKENS", "check_xlsx_integrity"]

if __name__ == "__main__":
    raise SystemExit(main())
