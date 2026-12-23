from odoo import http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal, pager

PER_PAGE = 30


class ClubNetReportsPortal(CustomerPortal):
    """Portal members have no access to the records themselves, so what's
    read with sudo() here is only what the checks above it allow."""

    def _club_reports_render(self, template, page_name, **values):
        return request.render("club_netcontrol." + template, {
            **self._prepare_portal_layout_values(), "page_name": page_name,
            "can_read_reports": request.env["club.net.report"]._portal_can_read(request.env.user), **values,
        })

    @http.route(["/my/club/net-reports", "/my/club/net-reports/page/<int:page>"], type="http", auth="user",
                methods=["GET"], website=True, sitemap=False)
    def my_club_net_reports(self, page=1, **kw):
        Report = request.env["club.net.report"]
        if not Report._portal_can_read(request.env.user):
            return request.redirect("/my/club/check-ins")
        Report = Report.sudo()
        pages = pager(url="/my/club/net-reports", total=Report.search_count([]), page=page, step=PER_PAGE)
        reports = Report.search([], limit=PER_PAGE, offset=pages["offset"])
        mine = request.env["club.net.checkin"].sudo().search([
            ("report_id", "in", reports.ids), ("partner_id", "=", request.env.user.partner_id.id)]).report_id
        return self._club_reports_render("portal_my_net_reports", "club_net_reports", reports=reports, mine=mine, pager=pages)

    @http.route("/my/club/net-reports/<int:report_id>", type="http", auth="user", methods=["GET"], website=True, sitemap=False)
    def my_club_net_report(self, report_id, **kw):
        Report = request.env["club.net.report"]
        report = Report.sudo().search([("id", "=", report_id)]) if Report._portal_can_read(request.env.user) else None
        if not report:
            return request.not_found()
        return self._club_reports_render("portal_my_net_report", "club_net_report", report=report,
                                         me=request.env.user.partner_id.id)

    @http.route(["/my/club/check-ins", "/my/club/check-ins/page/<int:page>"], type="http", auth="user",
                methods=["GET"], website=True, sitemap=False)
    def my_club_checkins(self, page=1, **kw):
        Checkin = request.env["club.net.checkin"].sudo()
        domain = [("partner_id", "=", request.env.user.partner_id.id)]
        pages = pager(url="/my/club/check-ins", total=Checkin.search_count(domain), page=page, step=PER_PAGE)
        checkins = Checkin.search(domain, order="checked_in_at desc, id desc", limit=PER_PAGE, offset=pages["offset"])
        return self._club_reports_render("portal_my_net_checkins", "club_net_checkins", checkins=checkins, pager=pages)
