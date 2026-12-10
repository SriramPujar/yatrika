"""
Agent 3: Budget & Expense Model
Machine Learning Budget Regression (Random Forest 90.9% R2) and category financial allocations.
"""

import os
import joblib
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
WEIGHTS_PATH = BASE_DIR / "backend" / "agents_models" / "trained_weights" / "trip_budget_rf_model.pkl"


class BudgetExpenseModel:
    """Agent 3: Budget & Expense Model using trained Random Forest Regressor."""

    def __init__(self, model_path: str = None):
        self.model_path = Path(model_path) if model_path else WEIGHTS_PATH
        self.model = None
        self._load_model()

    def _load_model(self):
        if self.model_path.exists():
            try:
                self.model = joblib.load(self.model_path)
            except Exception as e:
                print(f"[Agent 3] Warning: Could not load trip budget model: {e}")

    def predict_expected_cost_ml(self, days: int, travelers: int, distance_km: float,
                                transport_mode: str = "train", hotel_tier: str = "budget") -> float:
        """
        Predicts expected total trip expense in ₹ INR using trained 90.9% R2 ML model.
        """
        if self.model:
            try:
                # Map transport mode
                mode_map = {"train": "Express Train", "bus": "State Bus", "car": "Self Drive / Cab", "flight": "Flight"}
                t_mode = mode_map.get(transport_mode.lower(), "Express Train")

                tier_map = {"luxury": "Luxury", "adventure": "Mid-range", "nature": "Budget", "budget": "Budget", "family": "Mid-range"}
                h_tier = tier_map.get(hotel_tier.lower(), "Mid-range")

                df_in = pd.DataFrame([{
                    "days": int(days),
                    "travelers": int(travelers),
                    "distance_km": float(distance_km),
                    "transport_mode": t_mode,
                    "hotel_tier": h_tier
                }])
                pred = self.model.predict(df_in)[0]
                return round(float(pred), 2)
            except Exception as e:
                print(f"[Agent 3] ML prediction fallback: {e}")

        # Heuristic fallback
        base = (days * 1800 + distance_km * 3.5) * travelers
        return round(base, 2)

    def calculate_stay_first_budget(self, total_budget: float, travelers: int, days: int,
                                   stay_info: dict, transit_fare: float) -> dict:
        """
        Itemized realistic budget calculation anchored to live Stay & Transit rates.
        Computes realistic dining, sightseeing, and contingency allowances instead of
        artificially inflating food/activities to consume 100% of a high target budget.
        """
        trav = max(1, int(travelers or 1))
        d_cnt = max(1, int(days or 1))
        nights = max(1, d_cnt - 1)
        stay_cost = round(float(stay_info.get("price_per_night", 2500) or 2500) * nights, 2)
        total_transit = round(float(transit_fare or 0) * trav, 2)

        remaining_for_local = max(0.0, float(total_budget or 0) - stay_cost - total_transit)

        # Realistic Indian dining & local sightseeing rates; align modest target budgets within target band
        per_day_target = float(total_budget or 0) / max(1, d_cnt * trav)
        daily_food_pp = 1200.0 if per_day_target >= 8000 else (850.0 if per_day_target >= 2500 else 650.0)
        daily_sight_pp = 800.0 if per_day_target >= 8000 else (550.0 if per_day_target >= 2500 else 350.0)

        ideal_food = round(trav * d_cnt * daily_food_pp, 2)
        ideal_sight = round(trav * d_cnt * daily_sight_pp, 2)
        ideal_buffer = round((stay_cost + total_transit + ideal_food + ideal_sight) * 0.10, 2)
        baseline_total = stay_cost + total_transit + ideal_food + ideal_sight + ideal_buffer

        if remaining_for_local >= (ideal_food + ideal_sight + ideal_buffer):
            # If user passed a realistic target budget (within ~1.85x of baseline, not an open ₹2L cap),
            # upgrade local culinary & sightseeing experiences so total utilization stays within ~88-95% of target.
            if float(total_budget or 0) > 0 and baseline_total < float(total_budget) * 0.85 and float(total_budget) <= baseline_total * 1.85:
                target_spend = round(float(total_budget) * 0.90, 2)
                extra_local = max(0.0, target_spend - baseline_total)
                food_cost = round(ideal_food + extra_local * 0.45, 2)
                sightseeing_cost = round(ideal_sight + extra_local * 0.40, 2)
                emergency_buffer = round(ideal_buffer + extra_local * 0.15, 2)
            else:
                food_cost = ideal_food
                sightseeing_cost = ideal_sight
                emergency_buffer = ideal_buffer
        elif remaining_for_local > 0:
            food_cost = round(remaining_for_local * 0.50, 2)
            sightseeing_cost = round(remaining_for_local * 0.35, 2)
            emergency_buffer = round(remaining_for_local - food_cost - sightseeing_cost, 2)
        else:
            food_cost = round(trav * d_cnt * 400.0, 2)
            sightseeing_cost = round(trav * d_cnt * 150.0, 2)
            emergency_buffer = round((stay_cost + total_transit + food_cost + sightseeing_cost) * 0.05, 2)

        committed_total = round(stay_cost + total_transit + food_cost + sightseeing_cost + emergency_buffer, 2)
        is_feasible = committed_total <= float(total_budget or 0) * 1.15
        pocket_balance = max(0.0, round(float(total_budget or 0) - committed_total, 2))

        pct_denom = committed_total if committed_total > 0 else 1.0

        return {
            "total_budget": committed_total,
            "total_budget_inr": committed_total,
            "target_budget_inr": round(float(total_budget or 0), 2),
            "daily_average": round(committed_total / d_cnt),
            "per_traveler_budget_inr": round(committed_total / trav, 2),
            "stay_cost_inr": stay_cost,
            "transit_cost_inr": total_transit,
            "food_cost_inr": food_cost,
            "sightseeing_cost_inr": sightseeing_cost,
            "emergency_buffer_inr": emergency_buffer,
            "committed_total_inr": committed_total,
            "remaining_pocket_balance_inr": pocket_balance,
            "is_feasible": is_feasible,
            "budget_status": "🟢 Within Target Budget" if committed_total <= float(total_budget or 0) else "🟡 Exceeds Target Budget",
            "daily_allowance_per_person_inr": round((food_cost + sightseeing_cost) / max(1, d_cnt * trav), 2),
            "breakdown": {
                "accommodation": {
                    "name": "Accommodation & Stay",
                    "amount": stay_cost,
                    "percentage": round((stay_cost / pct_denom) * 100, 1),
                    "details": f"Base Camp stay ({nights} night{'s' if nights > 1 else ''})"
                },
                "transportation": {
                    "name": "Inter-City & Local Transit",
                    "amount": total_transit,
                    "percentage": round((total_transit / pct_denom) * 100, 1),
                    "details": f"Transit allocation for {trav} traveler(s)"
                },
                "food_and_dining": {
                    "name": "Food & Dining",
                    "amount": food_cost,
                    "percentage": round((food_cost / pct_denom) * 100, 1),
                    "details": f"Regional meals (~₹{int(daily_food_pp)}/person/day) for {trav} traveler(s)"
                },
                "sightseeing_and_activities": {
                    "name": "Activities & Entry Tickets",
                    "amount": sightseeing_cost,
                    "percentage": round((sightseeing_cost / pct_denom) * 100, 1),
                    "details": "Sightseeing tickets & local transfers"
                },
                "emergency_and_buffer": {
                    "name": "Contingency & Misc Reserve",
                    "amount": emergency_buffer,
                    "percentage": round((emergency_buffer / pct_denom) * 100, 1),
                    "details": "10% reserve for shopping & unexpected costs"
                }
            },
            "saving_tips": [
                "Book inter-city train tickets 3-4 weeks in advance via IRCTC for lowest confirmed fares.",
                "Choose authentic regional dhabas & messes for delicious local specialties under ₹200/meal.",
                "Prioritize natural viewpoints, riverfronts, and public heritage monuments with minimal entry fees.",
                "Take local shared jeeps or state transport for mountain summit roads instead of solo private hires."
            ]
        }

