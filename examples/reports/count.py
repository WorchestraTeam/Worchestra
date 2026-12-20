from src.sdk import sdk

amounts = sdk.get("sales").read_text(encoding="utf-8").splitlines()
sdk.set("count", len(amounts))
