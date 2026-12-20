from pathlib import Path

from src.sdk import sdk

sales = Path("sales.txt")
sales.write_text(sdk.get("amounts").replace(",", "\n"), encoding="utf-8")
sdk.set("sales", sales)
