import base64
import hashlib
import json
from urllib.parse import parse_qs, urlencode, urlsplit

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests.common import HttpCase, tagged
from odoo.tools import mute_logger

VERIFIER = "v" * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
STATE = "s" * 32


@tagged("post_install", "-at_install")
class TestNetcontrolLogin(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.params = cls.env["ir.config_parameter"].sudo()
        cls.env["res.config.settings"].create({"netcontrol_url": "https://nets.example.org/"}).execute()
        cls.params.set_param("club_netcontrol.club", False)
        cls.key = cls.params.get_param("club_netcontrol.key")
        cls.member = cls.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Portal Pat", "login": "netcontrol.test@example.org", "password": "portal-pat-password",
            "group_ids": [Command.set([cls.env.ref("base.group_portal").id])],
        })
        cls.member.partner_id.write({"callsign": "w7pat", "email": "changed@example.com"})

    def _api(self, path, data, key=None):
        return self.url_open("/netcontrol/api/" + path, data=json.dumps(data), headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + (self.key if key is None else key)})

    def _go(self, **kw):
        query = urlencode({"state": STATE, "challenge": CHALLENGE, **kw})
        return self.url_open("/netcontrol/login?" + query, allow_redirects=False)

    def _code(self):
        response = self._go()
        self.assertEqual(response.status_code, 303)
        return parse_qs(urlsplit(response.headers["Location"]).query)["code"][0]

    def test_portal_member_signs_in(self):
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")
        response = self._go()
        self.assertTrue(response.headers["Location"].startswith("https://nets.example.org/auth/odoo/callback?"))
        sent = parse_qs(urlsplit(response.headers["Location"]).query)
        self.assertEqual(sent["state"], [STATE])
        person = self._api("login", {"code": sent["code"][0], "verifier": VERIFIER}).json()
        self.assertEqual(person, {
            "subject": "%s:%s" % (self.params.get_param("database.uuid"), self.member.id),
            "name": "Portal Pat", "email": "netcontrol.test@example.org", "callsign": "W7PAT", "current_member": False,
        })
        # Only once.
        self.assertEqual(self._api("login", {"code": sent["code"][0], "verifier": VERIFIER}).json(), {})

    def test_free_member_is_current(self):
        self.member.partner_id.free_member = True
        self.assertTrue(self.env["club.netcontrol.code"]._person(self.member)["current_member"])

    def test_signed_out_goes_to_sign_in_first(self):
        response = self._go()
        self.assertIn("/web/login", response.headers["Location"])
        self.assertIn("challenge", response.headers["Location"])
        self.assertFalse(self.env["club.netcontrol.code"].search([]))

    def test_code_is_worthless_without_the_rest(self):
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")
        with mute_logger("odoo.addons.club_netcontrol.controllers.main"):
            for key in ("", "wrong"):
                self.assertEqual(self._api("login", {"code": self._code(), "verifier": VERIFIER}, key=key).status_code, 401)
        self.assertEqual(self._api("login", {"code": self._code(), "verifier": "w" * 64}).json(), {})
        code = self._code()
        self.env.cr.execute("UPDATE club_netcontrol_code SET create_date = create_date - interval '2 minutes'")
        self.assertEqual(self._api("login", {"code": code, "verifier": VERIFIER}).json(), {})

    def test_deactivated_after_the_code_was_made(self):
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")
        code = self._code()
        self.member.active = False
        self.assertEqual(self._api("login", {"code": code, "verifier": VERIFIER}).json(), {})

    def test_never_sends_anyone_elsewhere(self):
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")
        location = self._go(redirect_uri="https://evil.example.com", url="https://evil.example.com").headers["Location"]
        self.assertTrue(location.startswith("https://nets.example.org/"))

    def test_odd_requests(self):
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")
        self.assertEqual(self._go(state="short").status_code, 404)
        self.assertEqual(self._go(challenge="nope").status_code, 404)
        for body in ("[]", "not json"):
            response = self.url_open("/netcontrol/api/login", data=body, headers={
                "Content-Type": "application/json", "Authorization": "Bearer " + self.key})
            self.assertEqual(response.status_code, 400)

    def test_switched_off(self):
        self.params.set_param("club_netcontrol.url", False)
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")
        self.assertEqual(self._go().status_code, 404)
        self.assertEqual(self._api("check", {}).status_code, 404)

    def test_portal_button_after_netcontrol_connects(self):
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")
        self.assertNotIn("Open NetControl", self.url_open("/my/club").text)
        self.assertEqual(self._api("check", {"club": "the-club"}).json(), {"netcontrol_url": "https://nets.example.org"})
        self.assertIn("https://nets.example.org/?club_start=the-club", self.url_open("/my/club").text)

    def test_settings(self):
        self.assertGreaterEqual(len(self.key), 40)
        self.env["res.config.settings"].create({}).execute()
        self.assertEqual(self.params.get_param("club_netcontrol.key"), self.key)
        self.env["res.config.settings"].create({}).action_netcontrol_new_key()
        self.assertNotEqual(self.params.get_param("club_netcontrol.key"), self.key)
        for bad in ("nets.example.org", "javascript:alert(1)", "https://nets.example.org/path"):
            with self.assertRaises(ValidationError):
                self.env["res.config.settings"].create({"netcontrol_url": bad})
