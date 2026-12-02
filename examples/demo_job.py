import csv
import json
from pathlib import Path


input_path = next(Path("../inputs").glob("*"), None)
if input_path is None:
    orders = [1200, 850, 950]
else:
    with input_path.open(encoding="utf-8", newline="") as input_file:
        orders = [int(row["amount"]) for row in csv.DictReader(input_file)]

total = sum(orders)
report = {
    "order_count": len(orders),
    "total": total,
    "average_order": total / len(orders) if orders else 0,
}

Path("report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(f"Processed {report['order_count']} orders. Total: {report['total']}.")
print("Saved report.json")
