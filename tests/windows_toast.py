"""Optional integration check. Send a silent test toast under Ghostie's own app ID."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from notification_listener import Monitor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", help="Registered Ghostie package family name")
    args = parser.parse_args()
    if not re.fullmatch(r"Ghostie\.LittleGhost_[a-z0-9]{13}", args.family):
        parser.error("Expected a registered Ghostie.LittleGhost package family.")

    from winrt.windows.data.xml.dom import XmlDocument
    import winrt.windows.foundation  # noqa: F401
    from winrt.windows.ui.notifications import ToastNotification, ToastNotificationManager

    app_id = args.family + "!Ghostie"
    ready = threading.Event()
    passed = threading.Event()
    title = "Ghostie test"
    body = "Checking Windows notification capture. No action needed."

    def status(state, detail):
        print(state, detail)
        if state == "RUNNING":
            ready.set()

    def captured(toast):
        if toast.title == title and toast.body == body and toast.created.tzinfo:
            passed.set()

    worker = Monitor(lambda name, uid: uid == app_id or name == "Ghostie", captured, status)
    worker.start()
    try:
        if not ready.wait(6):
            print("The Python process could not start a listener. Check its Windows access.")
            return 1
        doc = XmlDocument()
        doc.load_xml(
            '<toast><visual><binding template="ToastGeneric">'
            f"<text>{title}</text><text>{body}</text>"
            '</binding></visual><audio silent="true"/></toast>'
        )
        toast = ToastNotification(doc)
        toast.expiration_time = datetime.now(timezone.utc) + timedelta(seconds=15)
        sender = ToastNotificationManager.create_toast_notifier_with_id(app_id)
        print("Windows sender setting", sender.setting.name)
        sender.show(toast)
        success = passed.wait(10)
        print("Matched Ghostie title, body and timestamp", success)
        return 0 if success else 1
    finally:
        worker.stop()
        worker.thread.join(2)


if __name__ == "__main__":
    raise SystemExit(main())
