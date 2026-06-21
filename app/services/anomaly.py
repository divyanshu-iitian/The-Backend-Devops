import statistics
from decimal import Decimal


# Merchants that only operate domestically (INR). USD transactions with these are flagged.
DOMESTIC_ONLY_MERCHANTS = {
    "Swiggy", "Zomato", "Ola", "IRCTC",
    "Jio Recharge", "BookMyShow", "HDFC ATM",
}


def detect_anomalies(rows: list[dict]) -> list[dict]:
    # Compute per-account median using valid amounts only
    account_amounts: dict[str, list[float]] = {}
    for row in rows:
        amount = row.get("_amount_obj")
        account_id = row.get("account_id") or ""
        if amount is not None and account_id:
            account_amounts.setdefault(account_id, []).append(float(amount))

    medians: dict[str, float] = {}
    for account, amounts in account_amounts.items():
        if amounts:
            medians[account] = statistics.median(amounts)

    for row in rows:
        amount = row.get("_amount_obj")
        account_id = row.get("account_id") or ""
        merchant = row.get("merchant") or ""
        currency = row.get("currency") or ""

        reasons = []

        # Rule 1: amount > 3x the account's median
        if amount is not None and account_id in medians:
            if float(amount) > 3 * medians[account_id]:
                reasons.append(
                    f"Amount {amount} exceeds 3x account median "
                    f"({medians[account_id]:.2f} for {account_id})"
                )

        # Rule 2: USD + domestic-only merchant
        if currency == "USD" and merchant in DOMESTIC_ONLY_MERCHANTS:
            reasons.append(f"USD transaction with domestic-only merchant ({merchant})")

        row["is_anomaly"] = bool(reasons)
        row["anomaly_reason"] = "; ".join(reasons) if reasons else None

    return rows
