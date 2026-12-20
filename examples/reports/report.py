from src.sdk import sdk

total = sdk.get("total")
count = sdk.get("count")
sdk.set("summary", {"total": total, "count": count, "average": total / count})
