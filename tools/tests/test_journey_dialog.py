import unittest

from tools.harness.journeys import Journey
from tools.harness.protocol import ProtocolError


def dialog(instance, line=1, ready=True):
    return {"root": "dialog", "dialog": {"instance": instance, "line": line, "ready": ready}}


class _PagedDialog:
    """One press reveals a line. The next press advances it. The last press closes."""

    def __init__(self, lines):
        self.lines = lines
        self.line = 1
        self.ready = False
        self.closed = False

    def snapshot(self):
        if self.closed:
            return {"root": "overworld"}
        return dialog(1, self.line, self.ready)

    def after(self, command):
        if self.closed or command != "press a":
            return self.snapshot()
        if not self.ready:
            self.ready = True
        elif self.line >= self.lines:
            self.closed = True
        else:
            self.line += 1
            self.ready = False
        return self.snapshot()


class DialogJourneyTests(unittest.TestCase):
    def driver(self, initial, following):
        driver = object.__new__(Journey)
        driver.state = initial
        driver.presses = []
        states = iter(following)

        def send(command):
            driver.presses.append(command)
            driver.state = next(states)

        driver.send = send
        return driver

    def _page_driver(self, lines):
        page = _PagedDialog(lines)
        driver = object.__new__(Journey)
        driver.state = page.snapshot()

        def send(command):
            driver.state = page.after(command)

        driver.send = send
        return driver, page

    def test_nickname_decline_returns_to_the_received_dialog(self):
        driver = object.__new__(Journey)
        driver.state = {"root": "naming"}
        seen = []

        def send(*commands):
            seen.append(commands)
            if commands == ("press b",):
                driver.state = dialog(2, ready=True)
            elif commands[0] == "wait 12":
                driver.state = {"root": "overworld"}
            return driver.state

        driver.send = send
        driver.dismiss_nickname()
        self.assertEqual(seen[0], ("press b",))
        self.assertEqual(driver.state["root"], "overworld")

    def test_oak_opening_length_dialog_finishes(self):
        # Story.oakSteps text is 36 authored lines, pushed as one dialog.
        driver, page = self._page_driver(36)
        driver.dialog()
        self.assertEqual(driver.state["root"], "overworld")
        self.assertEqual(page.line, 36)

    def test_advancing_dialog_still_stops_past_the_bound(self):
        driver, _page = self._page_driver(80)
        with self.assertRaisesRegex(ProtocolError, "dialog exceeded 96 semantic presses"):
            driver.dialog()
        self.assertEqual(driver.state["root"], "dialog")

    def test_ready_callback_can_open_new_dialog_at_same_line(self):
        driver = self.driver(dialog(8), [dialog(9, ready=False), dialog(9), {"root": "event"}])
        driver.dialog()
        self.assertEqual(driver.presses, ["wait 12", "press a", "wait 12"])
        self.assertEqual(driver.state["root"], "event")

    def test_ready_same_instance_and_line_still_fails(self):
        def stuck():
            while True:
                yield dialog(8)

        driver = self.driver(dialog(8), stuck())
        with self.assertRaisesRegex(ProtocolError, "failed to advance"):
            driver.dialog()
        self.assertEqual(driver.presses, ["wait 12", "press a", "wait 45"] * 5 + ["wait 12", "press a"])

    def test_same_instance_next_line_is_progress(self):
        driver = self.driver(dialog(8), [dialog(8, line=2), {"root": "overworld"}])
        driver.dialog()
        self.assertEqual(driver.presses, ["wait 12", "wait 12"])
