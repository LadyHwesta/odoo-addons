# -*- coding: utf-8 -*-
from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.sale.controllers.portal import CustomerPortal as SalePortal, PaymentPortal
from odoo.addons.website_sale.controllers.main import WebsiteSale


class OrderingWebsiteSale(WebsiteSale):

    def _check_cart(self, order_sudo):
        if not request.env.user._portal_can_order():
            return request.redirect('/shop/cart?ordering_blocked=1')
        return super()._check_cart(order_sudo)


class OrderingSalePortal(SalePortal):

    @http.route()
    def portal_quote_accept(self, order_id, access_token=None, name=None, signature=None):
        if not request.env.user._portal_can_order():
            return {'error': request.env['sale.order']._portal_ordering_refused_message()}
        return super().portal_quote_accept(order_id, access_token=access_token, name=name,
                                           signature=signature)


class OrderingPaymentPortal(PaymentPortal):
    """On the class that has the payment route: from CustomerPortal it isn't
    an override, and Odoo refuses every payment made from a quote."""

    @http.route()
    def portal_order_transaction(self, order_id, access_token, **kwargs):
        if not request.env.user._portal_can_order():
            raise ValidationError(request.env['sale.order']._portal_ordering_refused_message())
        return super().portal_order_transaction(order_id, access_token, **kwargs)


class TeamPortal(CustomerPortal):

    def _is_company_admin(self):
        partner = request.env.user.partner_id
        return (request.env.user.share and partner.portal_company_admin
                and partner.commercial_partner_id != partner)

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'team_count' in counters:
            values['team_count'] = (len(request.env.user.partner_id._portal_team_members())
                                    if self._is_company_admin() else 0)
        return values

    @http.route('/my/team', type='http', auth='user', website=True, methods=['GET', 'POST'])
    def portal_my_team(self, **post):
        if not self._is_company_admin():
            return request.redirect('/my')
        me = request.env.user.partner_id
        members = me._portal_team_members()
        message = None
        if request.httprequest.method == 'POST':
            member = members.filtered(lambda p: p.id == int(post.get('partner_id') or 0))
            field = post.get('field')
            if member and field in ('portal_can_order', 'portal_company_admin'):
                value = post.get('value') == '1'
                if member == me and not value:
                    message = request.env._("You can't turn this off for yourself. Ask another "
                                            "administrator.")
                elif field == 'portal_can_order' and not value and member.portal_company_admin:
                    message = request.env._("Administrators can always order. Remove the "
                                            "administrator tick first.")
                else:
                    member.sudo().write({field: value})
                    return request.redirect('/my/team?saved=1')
        values = self._prepare_portal_layout_values()
        values.update({
            'members': members,
            'me': me,
            'message': message,
            'saved': post.get('saved'),
            'page_name': 'team',
        })
        return request.render('portal_company_ordering.portal_my_team', values)
