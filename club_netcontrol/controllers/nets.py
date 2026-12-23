from odoo import _, http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal

from ..models.club_netcontrol import NetcontrolError
from .main import netcontrol_link


class ClubNetsPortal(CustomerPortal):

    def _club_nets_message(self, done):
        return {
            "signed": ("success", _("You're signed up. NetControl emails you a confirmation if its email is set up.")),
            "cancelled": ("success", _("You've given up that date, so someone else can take it.")),
            "taken": ("warning", _("Someone else just took that one.")),
            "refused": ("warning", _("NetControl didn't accept that. The list below is up to date.")),
            "offline": ("warning", _("NetControl didn't answer, so check the list before trying again.")),
        }.get(done)

    @http.route("/my/club/nets", type="http", auth="user", methods=["GET"], website=True, sitemap=False)
    def my_club_nets(self, done=None, **kw):
        link = netcontrol_link()
        if not link:
            return request.not_found()
        slots, problem = [], None
        try:
            slots = request.env["club.netcontrol"]._slots(request.env.user)
            if slots is None:
                problem = "connect"
        except NetcontrolError:
            problem = "offline"
        values = self._prepare_portal_layout_values()
        values.update({
            "page_name": "club_nets", "days": slots, "problem": problem, "netcontrol_link": link,
            "message": self._club_nets_message(done),
        })
        return request.render("club_netcontrol.portal_my_club_nets", values)

    def _club_nets_do(self, done, path, **data):
        try:
            request.env["club.netcontrol"]._call(path, request.env.user, **data)
        except NetcontrolError as exc:
            done = {0: "offline", 409: "taken"}.get(exc.status, "refused")
        return request.redirect("/my/club/nets?done=" + done)

    @http.route("/my/club/nets/sign-up", type="http", auth="user", methods=["POST"], website=True, sitemap=False)
    def my_club_nets_sign_up(self, schedule_id="", date="", role="", **kw):
        return self._club_nets_do("signed", "signups", schedule_id=schedule_id, date=date, role=role)

    @http.route("/my/club/nets/cancel", type="http", auth="user", methods=["POST"], website=True, sitemap=False)
    def my_club_nets_cancel(self, signup_id="", **kw):
        return self._club_nets_do("cancelled", "signups/cancel", signup_id=signup_id)
