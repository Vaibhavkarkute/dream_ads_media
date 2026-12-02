"""Live inventory and expiry analytics for the in-process booking adapter.

Only confirmed/executing bookings create booked or expiry map states. Inventory
fixtures with a future availability date are marked for date confirmation rather
than being represented as booked or immediately available.
"""

import datetime
from decimal import Decimal
from typing import Dict, List, Mapping, Optional

ACTIVE_STATUSES = {"Confirmed", "In Execution"}
REALIZED_STATUSES = ACTIVE_STATUSES | {"Completed"}


class ProductionAnalyticsAndExpiryService:
    def __init__(self, inventory: List[Dict], bookings: Optional[Mapping[str, Dict]] = None, payment_ledgers: Optional[Mapping[str, Dict]] = None, refunds: Optional[Mapping[str, Dict]] = None):
        self.inventory = inventory
        self.bookings = bookings if bookings is not None else {}
        self.payment_ledgers = payment_ledgers if payment_ledgers is not None else {}
        self.refunds = refunds if refunds is not None else {}
        self.reference_date = datetime.date.today()
        self._seed_operational_telemetry()

    def _seed_operational_telemetry(self):
        """Refresh derived UI state from dates and real in-process booking rows."""
        today = datetime.date.today()
        self.reference_date = today
        for item in self.inventory:
            current = []
            for booking in self.bookings.values():
                if booking.get("asset_id") != item.get("id") or booking.get("status") not in ACTIVE_STATUSES:
                    continue
                start, end = booking.get("start_date"), booking.get("end_date")
                if start and end and start <= today <= end:
                    current.append(booking)
            if current:
                end_date = min((row["end_date"] for row in current), default=today)
                days_left = max(0, (end_date - today).days)
                color = "orange" if days_left <= 7 else "red"
                selected = min(current, key=lambda row: row.get("end_date", today))
                item.update({
                    "live_status": "expiring" if color == "orange" else "booked",
                    "map_pin_color": color,
                    "days_to_expiry": days_left,
                    "campaign_start_date": selected["start_date"].isoformat(),
                    "campaign_end_date": selected["end_date"].isoformat(),
                    "current_advertiser": selected.get("customer_id"),
                })
                continue

            available_from = item.get("availability")
            try:
                from_date = datetime.date.fromisoformat(str(available_from)[:10]) if available_from and available_from != "Immediate" else None
            except ValueError:
                from_date = None
            if item.get("is_immediate") or available_from == "Immediate" or (from_date and from_date <= today):
                item.update({"live_status": "available", "map_pin_color": "green", "days_to_expiry": 0, "campaign_start_date": None, "campaign_end_date": None, "current_advertiser": None})
            else:
                days_until = (from_date - today).days if from_date else None
                item.update({"live_status": "check_dates", "map_pin_color": "gray", "days_to_expiry": 0, "days_until_available": days_until, "campaign_start_date": None, "campaign_end_date": None, "current_advertiser": None})

    def get_map_3color_summary(self, color_filter: Optional[str] = None, area: Optional[str] = None) -> Dict:
        self._seed_operational_telemetry()
        counts = {"red": 0, "orange": 0, "green": 0, "gray": 0}
        pins = []
        for item in self.inventory:
            if item.get("status") != "Approved":
                continue
            color = item.get("map_pin_color", "gray")
            counts[color] = counts.get(color, 0) + 1
            if color_filter and color != color_filter.lower():
                continue
            if area and area.lower() not in item.get("area", "").lower():
                continue
            pins.append({
                "asset_id": item["id"], "title": item["title"], "area": item["area"],
                "format_code": item["format_code"], "lat": item["lat"], "lng": item["lng"],
                "live_status": item["live_status"], "map_pin_color": color,
                "days_to_expiry": item["days_to_expiry"], "days_until_available": item.get("days_until_available"),
                "campaign_end_date": item["campaign_end_date"], "display_cost_pm": item["display_cost_pm"],
                "is_demo_data": bool(item.get("is_demo_data", False)),
            })
        return {"counts": counts, "total_filtered": len(pins), "pins": pins, "date_check_notice": "Gray means the source inventory has a future or unconfirmed availability date."}

    def get_daily_availability_forecast(self) -> Dict:
        self._seed_operational_telemetry()
        available_now = sum(1 for asset in self.inventory if asset.get("map_pin_color") == "green")
        gray = [asset for asset in self.inventory if asset.get("map_pin_color") == "gray"]
        bookings = [b for b in self.bookings.values() if b.get("status") in ACTIVE_STATUSES]
        def ending_within(days: int) -> int:
            return len({b.get("asset_id") for b in bookings if b.get("end_date") and 0 <= (b["end_date"] - self.reference_date).days <= days})
        def available_by(days: int) -> int:
            return len({asset["id"] for asset in gray if asset.get("days_until_available") is not None and asset["days_until_available"] <= days})
        return {
            "reference_date": self.reference_date.isoformat(),
            "available_today": available_now,
            "releasing_tomorrow": ending_within(1),
            "available_tomorrow_total": available_now + ending_within(1),
            "releasing_in_3_days": ending_within(3),
            "available_in_3_days_total": available_now + ending_within(3),
            "releasing_in_7_days": ending_within(7),
            "available_in_7_days_total": available_now + ending_within(7),
            "releasing_in_15_days": ending_within(15),
            "available_in_15_days_total": available_now + ending_within(15),
            "releasing_in_30_days": ending_within(30),
            "available_in_30_days_total": available_now + ending_within(30),
            "availability_date_check": len(gray),
            "upcoming_available_7d": available_by(7),
        }

    def get_area_wise_sales_and_availability(self) -> List[Dict]:
        self._seed_operational_telemetry()
        by_area: Dict[str, Dict] = {}
        inventory_by_id = {asset["id"]: asset for asset in self.inventory}
        for asset in self.inventory:
            area = asset["area"]
            row = by_area.setdefault(area, {"area": area, "total_units": 0, "booked_red": 0, "expiring_orange": 0, "available_green": 0, "date_check_gray": 0, "active_banners_sold": 0, "collected_gross_inr": 0.0, "realized_net_sales_inr": 0.0})
            row["total_units"] += 1
            color = asset.get("map_pin_color", "gray")
            if color == "red":
                row["booked_red"] += 1
            elif color == "orange":
                row["expiring_orange"] += 1
            elif color == "green":
                row["available_green"] += 1
            else:
                row["date_check_gray"] += 1
        for booking_id, booking in self.bookings.items():
            if booking.get("status") not in REALIZED_STATUSES:
                continue
            asset = inventory_by_id.get(booking.get("asset_id"))
            if not asset:
                continue
            row = by_area[asset["area"]]
            ledger = self.payment_ledgers.get(booking_id, {})
            verified_rows = [p for p in ledger.get("payment_records", []) if p.get("status") == "Verified"]
            payment_ids = {p.get("payment_id") for p in verified_rows}
            collected = sum((Decimal(str(p.get("amount_inr", 0))) for p in verified_rows), Decimal("0.00"))
            collected = min(collected, Decimal(str(booking.get("total_payable", collected))))
            collected -= sum((Decimal(str(r.get("amount_inr", 0))) for r in self.refunds.values() if r.get("payment_id") in payment_ids and r.get("status") in {"Processed", "Completed", "Refunded", "Succeeded"}), Decimal("0.00"))
            collected = max(Decimal("0.00"), collected)
            row["collected_gross_inr"] += float(collected)
            taxable = booking.get("taxable_amount")
            total = booking.get("grand_total") or booking.get("total_payable")
            if taxable is not None and total:
                row["realized_net_sales_inr"] += round(float(min(Decimal(str(taxable)), collected * Decimal(str(taxable)) / Decimal(str(total)))), 2)
            if booking.get("status") in ACTIVE_STATUSES:
                row["active_banners_sold"] += 1
        return sorted(by_area.values(), key=lambda row: row["realized_net_sales_inr"], reverse=True)

    def get_period_sales_metrics(self, period: str = "month") -> Dict:
        """Return verified payments in the requested period; never project inventory rates."""
        normalized = period.lower()
        today = datetime.date.today()
        start = {
            "week": today - datetime.timedelta(days=today.weekday()),
            "month": today.replace(day=1),
            "quarter": today.replace(month=((today.month - 1) // 3) * 3 + 1, day=1),
            "year": today.replace(month=1, day=1),
        }.get(normalized)
        if normalized not in {"week", "month", "quarter", "year", "all"}:
            raise ValueError("period must be week, month, quarter, year, or all")
        gross = Decimal("0.00")
        net = Decimal("0.00")
        paid_by_booking = {}
        for booking_id, booking in self.bookings.items():
            if booking.get("status") not in REALIZED_STATUSES:
                continue
            ledger = self.payment_ledgers.get(booking_id, {})
            for payment in ledger.get("payment_records", []):
                if payment.get("status") != "Verified":
                    continue
                created_at = payment.get("created_at")
                if start is not None:
                    if not created_at:
                        continue
                    try:
                        payment_date = datetime.datetime.fromisoformat(str(created_at).replace("Z", "+00:00")).date()
                    except ValueError:
                        continue
                    if payment_date < start:
                        continue
                amount = Decimal(str(payment.get("amount_inr", 0)))
                paid_by_booking[booking_id] = paid_by_booking.get(booking_id, Decimal("0.00")) + amount
        for booking_id, paid in paid_by_booking.items():
            booking = self.bookings[booking_id]
            collected = min(paid, Decimal(str(booking.get("total_payable", paid))))
            ledger = self.payment_ledgers.get(booking_id, {})
            payment_ids = {row.get("payment_id") for row in ledger.get("payment_records", []) if row.get("status") == "Verified"}
            collected = max(Decimal("0.00"), collected - sum((Decimal(str(row.get("amount_inr", 0))) for row in self.refunds.values() if row.get("payment_id") in payment_ids and row.get("status") in {"Processed", "Completed", "Refunded", "Succeeded"}), Decimal("0.00")))
            gross += collected
            taxable, total = booking.get("taxable_amount"), booking.get("grand_total") or booking.get("total_payable")
            if taxable is not None and total:
                net += min(Decimal(str(taxable)), collected * Decimal(str(taxable)) / Decimal(str(total)))
        return {"period": normalized, "period_start": start.isoformat() if start else None, "period_basis": "in-process verified payment records", "banners_sold_count": len(paid_by_booking), "taxable_revenue_inr": round(float(net), 2), "gst_collected_inr": max(0.0, round(float(gross - net), 2)), "gross_revenue_inr": round(float(gross), 2)}

    def get_expiry_notifications(self) -> List[Dict]:
        self._seed_operational_telemetry()
        alerts = []
        for booking_id, booking in self.bookings.items():
            if booking.get("status") not in ACTIVE_STATUSES or not booking.get("end_date"):
                continue
            days_left = (booking["end_date"] - self.reference_date).days
            if not 0 <= days_left <= 7:
                continue
            asset = next((row for row in self.inventory if row["id"] == booking.get("asset_id")), None)
            if not asset:
                continue
            alerts.append({
                "notification_id": f"EXP-ALERT-{booking_id}", "asset_id": asset["id"], "title": asset["title"],
                "area": asset["area"], "days_to_expiry": days_left, "campaign_end_date": booking["end_date"].isoformat(),
                "current_advertiser": booking.get("customer_id"), "severity": "URGENT" if days_left <= 2 else "WARNING",
                "message": f"Booking {booking_id} at {asset['area']} expires in {days_left} day(s).",
            })
        return sorted(alerts, key=lambda row: row["days_to_expiry"])
