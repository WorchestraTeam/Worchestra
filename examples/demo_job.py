import csv
import json
from pathlib import Path

from src.sdk.sdk import get


try:
    input_path = get("sales")
except KeyError as error:
    if error.args != ("sales",):
        raise
    orders = [1200, 850, 950]
else:
    if not isinstance(input_path, Path):
        raise TypeError("The sales input must be a file")
    with input_path.open(encoding="utf-8", newline="") as input_file:
        orders = [int(row["amount"]) for row in csv.DictReader(input_file)]

total = sum(orders)
report = {
    "order_count": len(orders),
    "total": total,
    "average_order": total / len(orders) if orders else 0,
}
try:
    report["limit"] = get("limit")
except KeyError as error:
    if error.args != ("limit",):
        raise

Path("report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(f"Processed {report['order_count']} orders. Total: {report['total']}.")
print("Saved report.json")
