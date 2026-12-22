"""Consentable signals and the metrics derived from them."""

SIGNALS = ["activity", "sleep", "meals", "medication", "communication", "mood", "location"]
METRIC_SIGNAL = {"wake_hour": "sleep", "sleep_hour": "sleep", "steps": "activity", "meals": "meals",
                 "med_confirm": "medication", "calls": "communication", "mood": "mood"}
LABEL = {"wake_hour": "wake-up time", "sleep_hour": "bedtime", "steps": "daily activity (steps)", "meals": "meals reported",
         "med_confirm": "medication confirmations", "calls": "family calls", "mood": "self-reported mood"}
