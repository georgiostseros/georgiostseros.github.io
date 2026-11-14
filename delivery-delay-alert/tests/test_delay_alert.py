import shutil
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import delay_alert as da  # noqa: E402
from mailer import FileMailer  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
TODAY = date(2026, 11, 20)


def test_late_query_rules():
    late = da.late_deliveries(da.load_database(DATA), TODAY)
    sns = set(late["sn_id"])
    assert sns == {880101, 880103, 880104, 880106, 880108}
    assert 880107 not in sns   # status still SCHEDULED but goods received
    assert 880105 not in sns   # due today, not late yet
    assert 880110 not in sns   # future date
    assert 880109 not in sns   # cancelled
    assert list(late["days_late"]) == sorted(late["days_late"], reverse=True)


def test_reminder_plan_skips_fca_and_already_reminded():
    late = da.late_deliveries(da.load_database(DATA), TODAY)
    to_send, skipped = da.plan_reminders(late, pd.read_csv(DATA / "reminder_log.csv"))
    reasons = dict(zip(skipped["sn_id"], skipped["skip_reason"]))
    assert reasons[880104].startswith("FCA")
    assert reasons[880106] == "Already reminded"
    assert set(to_send["sn_id"]) == {880101, 880103, 880108}


def test_second_run_sends_no_duplicate_reminders(tmp_path):
    log_csv = tmp_path / "reminder_log.csv"
    shutil.copy(DATA / "reminder_log.csv", log_csv)
    first = da.run(DATA, TODAY, FileMailer(tmp_path / "out1"), log_csv)
    second = da.run(DATA, TODAY, FileMailer(tmp_path / "out2"), log_csv)
    assert first["reminders"] == 3
    assert second["reminders"] == 0
    assert second["skipped"] == 5


def test_supplier_email_has_buyer_in_bcc_and_team_in_cc(tmp_path):
    log_csv = tmp_path / "reminder_log.csv"
    shutil.copy(DATA / "reminder_log.csv", log_csv)
    mailer = FileMailer(tmp_path / "out")
    da.run(DATA, TODAY, mailer, log_csv)
    fjord = next(m for m in mailer.sent if "Fjordline" in m["Subject"])
    assert fjord["Bcc"] == "l.brandt@halden-retail.example"
    assert fjord["Cc"] == da.TEAM
    assert "18.11.2026" in fjord.get_body(("html",)).get_content()


def test_no_late_deliveries_sends_nothing(tmp_path):
    mailer = FileMailer(tmp_path / "out")
    result = da.run(DATA, date(2026, 11, 1), mailer, tmp_path / "log.csv")
    assert result == {"late": 0, "reminders": 0, "skipped": 0}
    assert mailer.sent == []
