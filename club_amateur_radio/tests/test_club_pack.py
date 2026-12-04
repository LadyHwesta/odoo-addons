# -*- coding: utf-8 -*-
from datetime import date, timedelta

from psycopg2 import IntegrityError

from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestEvacuationZone(TransactionCase):
    def test_zone_member_count_and_unique_code(self):
        zone = self.env["club.evacuation.zone"].create({"name": "North Ridge", "code": "NR"})
        self.env["res.partner"].create({"name": "M1", "evacuation_zone_id": zone.id})
        self.env["res.partner"].create({"name": "M2", "evacuation_zone_id": zone.id})
        zone.invalidate_recordset()
        self.assertEqual(zone.member_count, 2)
        self.assertIn("NR", zone.display_name)
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), \
                self.env.cr.savepoint():
            self.env["club.evacuation.zone"].create({"name": "Dup", "code": "NR"})

    def test_zone_menu_under_club_configuration(self):
        menu = self.env.ref("club_amateur_radio.menu_club_config_evacuation_zones")
        self.assertEqual(menu.parent_id, self.env.ref("club_membership.menu_club_config"))

    def test_printed_roster_has_call_sign_and_zone(self):
        zone = self.env["club.evacuation.zone"].create({"name": "Bear Valley", "code": "BV"})
        partner = self.env["res.partner"].create({
            "name": "Roster Ron", "callsign": "w7ron", "evacuation_zone_id": zone.id})
        report = self.env.ref("club_membership.action_report_member_roster")
        html, _typ = self.env["ir.actions.report"]._render_qweb_html(
            report.report_name, partner.ids)
        self.assertIn(b"W7RON", html)
        self.assertIn(b"Bear Valley (BV)", html)

    def test_roster_groups_by_zone(self):
        action = self.env.ref("club_membership.member_roster_action")
        self.assertIn("search_default_group_zone", action.context)


@tagged("post_install", "-at_install")
class TestClubPortalLicence(HttpCase):
    def test_my_club_shows_licence_and_zone(self):
        user = self.env["res.users"].create({
            "name": "Portal Ham", "login": "ham_portal", "password": "ham_portal",
            "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
        })
        zone = self.env["club.evacuation.zone"].create({"name": "North Ridge", "code": "NR"})
        user.partner_id.write({
            "callsign": "k9xyz",
            "ham_license_class": "general",
            "ham_license_expiry_date": date.today() + timedelta(days=20),
            "evacuation_zone_id": zone.id,
            "free_member": True,
        })
        self.authenticate("ham_portal", "ham_portal")
        body = self.url_open("/my/club").text
        self.assertIn("K9XYZ", body)
        self.assertIn("Renew soon", body)  # licence within the warn window
        self.assertIn("North Ridge", body)
        home = self.url_open("/my").text
        self.assertIn("Membership, licence, gear and volunteering", home)
