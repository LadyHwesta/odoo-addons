import hmac
import logging
import re
from urllib.parse import urlencode

from odoo import http
from odoo.http import request

from odoo.addons.club_membership.controllers.portal import ClubPortal

_logger = logging.getLogger(__name__)


def _param(name):
    return request.env["ir.config_parameter"].sudo().get_param("club_netcontrol." + name) or ""


def netcontrol_link():
    """Opens NetControl and signs the member straight in. Empty until the
    club's NetControl admin has connected it."""
    url, club = _param("url"), _param("club")
    return "%s/?%s" % (url, urlencode({"club_start": club})) if url and club else ""


class NetcontrolLogin(http.Controller):

    @http.route("/netcontrol/login", type="http", auth="user", methods=["GET"], website=True, sitemap=False)
    def netcontrol_login(self, state="", challenge="", **kw):
        """NetControl sends the member's browser here. Odoo makes them sign in
        first if they haven't, then this sends them back with a one-time code.
        They're only ever sent to the address in Settings, never to one taken
        from the request."""
        url = _param("url")
        if not url or not _param("key") or not re.fullmatch(r"[\w-]{16,128}", state) or not re.fullmatch(r"[\w-]{43}", challenge):
            return request.not_found()
        code = request.env["club.netcontrol.code"].sudo()._issue(request.env.user, challenge)
        response = request.redirect(url + "/auth/odoo/callback?" + urlencode({"code": code, "state": state}), code=303, local=False)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    def _authorized(self):
        key = _param("key")
        given = request.httprequest.headers.get("Authorization", "").removeprefix("Bearer ")
        return bool(key) and hmac.compare_digest(given.encode(), key.encode())

    def _api(self, answer):
        if not _param("url"):
            return request.not_found()
        if not self._authorized():
            _logger.warning("NetControl request with a wrong connection key from %s", request.httprequest.remote_addr)
            return request.make_json_response({"error": "wrong key"}, status=401)
        try:
            data = request.get_json_data()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return request.make_json_response({"error": "bad request"}, status=400)
        return request.make_json_response(answer(data))

    @http.route("/netcontrol/api/check", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def netcontrol_check(self, **kw):
        """Called when the club's NetControl admin saves the connection."""
        def answer(data):
            club = str(data.get("club") or "")
            if re.fullmatch(r"[a-z0-9-]{1,100}", club) and club != _param("club"):
                request.env["ir.config_parameter"].sudo().set_param("club_netcontrol.club", club)
            return {"netcontrol_url": _param("url")}
        return self._api(answer)

    @http.route("/netcontrol/api/login", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def netcontrol_api_login(self, **kw):
        def answer(data):
            codes = request.env["club.netcontrol.code"].sudo()
            user = codes._redeem(str(data.get("code") or ""), str(data.get("verifier") or ""))
            return codes._person(user) if user else {}
        return self._api(answer)


class NetcontrolClubPortal(ClubPortal):

    def _club_portal_values(self, partner):
        values = super()._club_portal_values(partner)
        values["netcontrol_link"] = netcontrol_link()
        values["can_read_net_reports"] = request.env["club.net.report"]._portal_can_read(request.env.user)
        return values
