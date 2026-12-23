from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests.common import HttpCase, TransactionCase, tagged

from ..models.club_netcontrol import NetcontrolError

CALL = "odoo.addons.club_netcontrol.models.club_netcontrol.ClubNetcontrol._call"


@tagged("post_install", "-at_install")
class TestNetcontrolReports(TransactionCase):
    def setUp(self):
        super().setUp()
        self.params = self.env["ir.config_parameter"].sudo()
        for name, value in (("url", "https://nets.example.org"), ("key", "the-key"), ("club", "the-club")):
            self.params.set_param("club_netcontrol." + name, value)
        self.Report = self.env["club.net.report"]
        self.now = fields.Datetime.now().replace(microsecond=0)
        self.there = {}     # what NetControl has
        self.asked = []
        self.pat = self.env["res.partner"].create({"name": "Pat Test", "callsign": "Q7PAT"})

    def _net(self, number, *callsigns, days_ago=1, **values):
        started = self.now - timedelta(days=days_ago)
        self.there[number] = {
            "id": number, "net_id": 1, "net": "Weekly", "net_type": "ham", "frequency": "146.52", "title": None, "notes": None, "timezone": "America/Los_Angeles",
            "started_at": started.isoformat() + "Z", "ended_at": (started + timedelta(minutes=42)).isoformat() + "Z",
            "is_activation": False, "ncs_callsign": "Q7PAT", "ncs_name": "Pat", "broadcaster_callsign": None,
            "broadcaster_name": None, "broadcast_label": None,
            "checkins": [{
                "id": number * 100 + i, "callsign": callsign, "name": "Someone", "checked_in_at": started.isoformat() + "+00:00",
                "signal_report": "59", "comments": None, "has_traffic": i == 0, "is_first": False,
            } for i, callsign in enumerate(callsigns)],
            **values,
        }

    def _update(self, everything=False):
        def call(_self, path, user=None, **data):
            if path == "reports":
                return [{"id": n["id"], "started_at": n["started_at"]} for n in self.there.values()]
            self.asked = data["ids"]
            return [self.there[number] for number in data["ids"]]
        with patch(CALL, call):
            self.asked = []
            self.Report._update(everything)
        return self.Report.search([("source", "=", "https://nets.example.org/the-club")])

    def test_report_and_matching(self):
        self._net(1, "Q7PAT/M", "Q1NEW", "VE7/Q7PAT")
        report = self._update()
        self.assertEqual((report.name, report.duration, report.checkin_count, report.known_count, report.traffic_count), ("Weekly", 42, 3, 2, 1))
        self.assertEqual(report.started_at, self.now - timedelta(days=1))
        self.assertEqual(report.ncs_partner_id, self.pat)
        self.assertEqual(report.checkin_ids.partner_id, self.pat)
        self.assertEqual(self.pat.net_checkin_count, 2)
        # They join later on.
        new = self.env["res.partner"].create({"name": "New", "callsign": "q1new"})
        self._update()
        self.assertEqual((new.net_checkin_count, report.known_count), (1, 3))

    def test_corrections_and_removals(self):
        self._net(1, "Q7PAT", "Q1NEW")
        report = self._update()
        pats = report.checkin_ids[0]
        self.there[1]["checkins"][0]["callsign"] = "Q9TYPO"
        self.there[1]["checkins"].pop()
        self.there[1]["title"] = "Renamed"
        self.assertEqual(self._update(), report)
        self.assertEqual(report.checkin_ids, pats)
        self.assertEqual((pats.callsign, pats.partner_id.id, report.title, report.known_count), ("Q9TYPO", False, "Renamed", 0))
        gone = self.there.pop(1)
        self.assertFalse(self._update())
        self.assertFalse(report.active or pats.active)
        self.there[1] = gone
        self.assertEqual(self._update(), report)
        self.assertTrue(pats.active)

    def test_only_asks_for_what_may_have_changed(self):
        self._net(1, days_ago=90)
        self._net(2)
        self._update()
        self.assertEqual(self.asked, [1, 2])
        self._update()
        self.assertEqual(self.asked, [2])
        self._update(everything=True)
        self.assertEqual(self.asked, [1, 2])

    def test_unchanged_is_not_written(self):
        self._net(1, "Q7PAT")
        report = self._update()
        with patch.object(type(self.Report), "write", side_effect=AssertionError), \
             patch.object(type(report.checkin_ids), "write", side_effect=AssertionError):
            self._update()

    def test_changed_call_sign_keeps_their_history(self):
        self._net(1, "Q7PAT")
        report = self._update()
        self.pat.callsign = "Q7P"
        self._update(everything=True)
        self.assertEqual(report.checkin_ids.partner_id, self.pat)
        other = self.env["res.partner"].create({"name": "Next Holder", "callsign": "Q7PAT"})
        self._update(everything=True)
        self.assertEqual(report.checkin_ids.partner_id, other)

    def test_family_sharing_a_gmrs_licence(self):
        ann, bo = self.env["res.partner"].create([{"name": n, "gmrs_callsign": "QQXH123"} for n in ("Ann Test", "Bo Test")])
        self._net(1, "QQXH123", "QQXH123", "Q7PAT", net_type="gmrs")
        self.there[1]["checkins"][1]["name"] = "bo test"
        checkins = self._update().checkin_ids
        self.assertEqual([c.partner_id for c in checkins], [self.env["res.partner"], bo, self.env["res.partner"]])
        self.assertFalse(ann.net_checkin_count)

    def test_another_netcontrol_with_the_same_numbers(self):
        self._net(1, "Q7PAT")
        old = self._update()
        self.params.set_param("club_netcontrol.club", "other-club")
        self._net(1, "Q1NEW")
        self._update()
        new = self.Report.search([("source", "=", "https://nets.example.org/other-club")])
        self.assertEqual(new.checkin_ids.callsign, "Q1NEW")
        self.assertEqual((old.active, old.checkin_ids.callsign), (False, "Q7PAT"))

    def test_not_answering_changes_nothing(self):
        self._net(1, "Q7PAT")
        report = self._update()
        with patch(CALL, side_effect=NetcontrolError(0)):
            self.Report._cron_update()
            with self.assertRaises(UserError):
                self.Report.action_update()
        self.assertTrue(report.active)

    def test_update_button(self):
        """As the list calls it, with the selected ids."""
        self._net(1, "Q7PAT")
        with patch(CALL, side_effect=lambda path, user=None, **data: list(self.there.values())):
            for selected in ([], self.Report.search([]).ids):
                self.assertEqual(call_kw(self.Report, "action_update", [selected], {})["tag"], "soft_reload")

    def test_who_can_see_them(self):
        self._net(1, "Q7PAT")
        report = self._update()
        staff = self.env["res.users"].create({"name": "S", "login": "nets.staff@example.org", "group_ids": [self.env.ref("base.group_user").id]})
        portal = self.env["res.users"].create({"name": "P", "login": "nets.portal@example.org", "group_ids": [self.env.ref("base.group_portal").id]})
        self.assertEqual(report.with_user(staff).checkin_ids.callsign, "Q7PAT")
        with self.assertRaises(AccessError):
            report.with_user(staff).write({"name": "x"})
        with self.assertRaises(AccessError):
            report.with_user(portal).read(["name"])
        with self.assertRaises(AccessError):
            self.Report.with_user(portal).action_update()


@tagged("post_install", "-at_install")
class TestNetReportsPortal(HttpCase):
    def setUp(self):
        super().setUp()
        self.env["ir.config_parameter"].sudo().search([("key", "=", "club_netcontrol.report_access")]).unlink()
        self.member = self.env["res.users"].create({
            "name": "Portal Pat", "login": "nets.reader@example.org", "password": "portal-pat-password",
            "group_ids": [self.env.ref("base.group_portal").id]})
        self.report, self.other = self.env["club.net.report"].create([{
            "name": name, "source": "test", "netcontrol_id": number, "timezone": "America/Los_Angeles",
            "started_at": "2026-12-16 03:30:00", "ended_at": "2026-12-16 04:10:00",
            "checkin_ids": [(0, 0, {"netcontrol_id": number * 10 + i, "callsign": callsign, "comments": comment, "partner_id": partner,
                                    "checked_in_at": "2026-12-16 03:35:00"}) for i, (callsign, comment, partner) in enumerate(lines)],
        } for number, name, lines in (
            (1, "Reader Net", [("Q7PAT", "mine <b>", self.member.partner_id.id), ("Q1ABC", "somebody else", False)]),
            (2, "Unattended Net", [("Q1ABC", "elsewhere", False)]))])
        self.authenticate("nets.reader@example.org", "portal-pat-password")

    def _access(self, value):
        self.env["ir.config_parameter"].sudo().set_param("club_netcontrol.report_access", value)

    def test_current_member_reads_reports(self):
        self.member.partner_id.free_member = True
        text = self.url_open("/my/club/net-reports").text
        self.assertIn("Unattended Net", text)
        self.assertEqual(text.count("You checked in"), 1)
        self.assertIn("Tue, Dec 15, 2026, 7:30", text)
        text = self.url_open("/my/club/net-reports/%s" % self.report.id).text
        self.assertIn("somebody else", text)
        self.assertIn("mine &lt;b&gt;", text)
        self.report.active = False
        self.assertEqual(self.url_open("/my/club/net-reports/%s" % self.report.id).status_code, 404)

    def test_others_only_see_their_own_check_ins(self):
        response = self.url_open("/my/club/net-reports")
        self.assertTrue(response.url.endswith("/my/club/check-ins"))
        self.assertIn("Reader Net", response.text)
        self.assertNotIn("Unattended Net", response.text)
        self.assertNotIn("somebody else", response.text)
        self.assertNotIn("/my/club/net-reports", response.text)
        self.assertEqual(self.url_open("/my/club/net-reports/%s" % self.report.id).status_code, 404)

    def test_who_can_read_is_a_setting(self):
        url = "/my/club/net-reports/%s" % self.report.id
        self._access("portal")
        self.assertEqual(self.url_open(url).status_code, 200)
        self._access("staff")
        self.member.partner_id.free_member = True
        self.assertEqual(self.url_open(url).status_code, 404)
        self.assertEqual(self.env["res.config.settings"].create({}).netcontrol_report_access, "staff")
