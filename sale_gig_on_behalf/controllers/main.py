# -*- coding: utf-8 -*-
from odoo import http
from odoo.exceptions import AccessError, MissingError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal


class GigSettlementPortal(CustomerPortal):

    @http.route('/my/orders/<int:order_id>/statement', type='http', auth='public', website=True, sitemap=False)
    def portal_gig_statement(self, order_id, access_token=None, **kwargs):
        """The organization's own statement: totals, never who bought."""
        try:
            order = self._document_check_access('sale.order', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        settlement = order.sudo().gig_settlement_id
        if not settlement:
            return request.redirect(order.get_portal_url())
        pdf, _type = request.env['ir.actions.report'].sudo()._render_qweb_pdf(
            'sale_gig_on_behalf.action_report_gig_settlement', settlement.ids)
        return request.make_response(pdf, headers=[
            ('Content-Type', 'application/pdf'), ('Content-Length', len(pdf)),
            ('Content-Disposition', http.content_disposition(f'Statement {order.name}.pdf'))])
