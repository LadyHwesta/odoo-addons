from unittest.mock import patch

import requests

from odoo import Command, http
from odoo.tests.common import HttpCase, tagged
from odoo.tools import mute_logger

LOGGER = "odoo.addons.club_netcontrol.models.club_netcontrol"
POST = "odoo.addons.club_netcontrol.models.club_netcontrol.requests.post"


def _answer(status, body=None):
    response = requests.Response()
    response.status_code = status
    response._content = requests.compat.json.dumps(body).encode() if body is not None else b""
    return response


def _slot(**duty):
    return {"schedule_id": 5, "net": "Weekly <Net>", "frequency": "146.52", "date": "2027-01-05", "time": "19:30",
            "timezone": "America/Los_Angeles", "duties": [{
                "role": "net_control", "label": "Net Control", "callsign": None, "name": None, "signup_id": None, "open": False, **duty}]}


@tagged("post_install", "-at_install")
class TestNetcontrolNets(HttpCase):
    def setUp(self):
        super().setUp()
        params = self.env["ir.config_parameter"].sudo()
        for name, value in (("url", "https://nets.example.org"), ("key", "the-key"), ("club", "the-club")):
            params.set_param("club_netcontrol." + name, value)
        self.member = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Portal Pat", "login": "netcontrol.test@example.org", "password": "portal-pat-password",
            "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
        })
        self.member.partner_id.callsign = "W7PAT"
        self.subject = "%s:%s" % (params.get_param("database.uuid"), self.member.id)
        self.authenticate("netcontrol.test@example.org", "portal-pat-password")

    def _page(self, answer):
        with patch(POST, return_value=answer) as post:
            return self.url_open("/my/club/nets").text, post

    def _submit(self, path, answer, **data):
        with patch(POST, return_value=answer) as post:
            response = self.url_open("/my/club/nets/" + path, data={"csrf_token": http.Request.csrf_token(self), **data}, allow_redirects=False)
        return response, post

    def test_open_date(self):
        text, post = self._page(_answer(200, {"connected": True, "slots": [_slot(open=True)]}))
        self.assertIn("Tue, Jan 5, 7:30 PM PST", text)
        self.assertIn("Weekly &lt;Net&gt;", text)
        self.assertIn("Sign up</button>", text)
        self.assertEqual(post.call_args.args[0], "https://nets.example.org/club/the-club/slots")
        self.assertEqual(post.call_args.kwargs["json"], {"subject": self.subject})
        self.assertEqual(post.call_args.kwargs["headers"], {"Authorization": "Bearer the-key"})

    def test_taken_and_mine(self):
        text, _post = self._page(_answer(200, {"connected": True, "slots": [_slot(callsign="K7ABC", name="Ann")]}))
        self.assertIn("K7ABC", text)
        self.assertNotIn("Sign up</button>", text)
        self.assertNotIn("Give up</button>", text)
        text, _post = self._page(_answer(200, {"connected": True, "slots": [_slot(callsign="W7PAT", signup_id=9)]}))
        self.assertIn("Give up</button>", text)

    def test_not_connected_or_not_answering(self):
        text, _post = self._page(_answer(200, {"connected": False, "slots": []}))
        self.assertIn("Open NetControl once", text)
        with mute_logger(LOGGER):
            for answer in (_answer(500), _answer(401), _answer(200)):
                text, _post = self._page(answer)
                self.assertTrue("isn't answering" in text or "isn&#39;t answering" in text or "Open NetControl once" in text)
            with patch(POST, side_effect=requests.ConnectionError):
                self.assertIn("answering right now", self.url_open("/my/club/nets").text)

    def test_sign_up_is_always_for_themselves(self):
        response, post = self._submit("sign-up", _answer(201, {"signup_id": 9}),
                                      schedule_id="5", date="2027-01-05", role="net_control", subject="someone-else")
        self.assertTrue(response.headers["Location"].endswith("/my/club/nets?done=signed"))
        self.assertEqual(post.call_args.kwargs["json"], {
            "schedule_id": "5", "date": "2027-01-05", "role": "net_control", "subject": self.subject})

    def test_give_up_and_refusals(self):
        response, post = self._submit("cancel", _answer(204), signup_id="9")
        self.assertTrue(response.headers["Location"].endswith("done=cancelled"))
        self.assertEqual(post.call_args.kwargs["json"], {"signup_id": "9", "subject": self.subject})
        for status, done in ((409, "taken"), (403, "refused"), (422, "refused")):
            response, _post = self._submit("sign-up", _answer(status, {"detail": "no"}), schedule_id="5", date="x", role="y")
            self.assertTrue(response.headers["Location"].endswith("done=" + done))

    def test_link_and_page_only_when_connected(self):
        self.assertIn("/my/club/nets", self.url_open("/my/club").text)
        self.env["ir.config_parameter"].sudo().set_param("club_netcontrol.club", False)
        self.assertNotIn("/my/club/nets", self.url_open("/my/club").text)
        self.assertEqual(self.url_open("/my/club/nets").status_code, 404)
