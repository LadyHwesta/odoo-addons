# -*- coding: utf-8 -*-
from odoo import _, http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal

from ..models.gig_timeline_import import MAX_FILE, MAX_MOMENTS

TIMELINE_LIMIT = 60


class GigBookingController(http.Controller):

    @http.route('/book', type='http', auth='public', website=True, sitemap=True)
    def book(self, **kwargs):
        """The booking request form: a normal website form that creates a
        lead (with Turnstile/reCAPTCHA, like any other website form)."""
        return request.render('sale_gig_booking.book_page', {
            'team': self._booking_team(),
            'gig_types': request.env['crm.lead']._fields['gig_type'].selection,
            'gig_settings': request.env['crm.lead']._fields['gig_setting'].selection,
            'hours': [(h / 2, '%d:%02d %s' % ((h // 2) % 12 or 12, (h % 2) * 30, 'am' if h < 24 else 'pm'))
                      for h in range(0, 48)],
        })

    @http.route('/book/thank-you', type='http', auth='public', website=True, sitemap=False)
    def book_thanks(self, **kwargs):
        return request.render('sale_gig_booking.book_thanks_page')

    def _booking_team(self):
        """The sales team booking requests from this website go to: the one
        chosen in Website Settings (Booking Requests Go To), else, in the
        website's own company, its lead team (set in the form editor) when
        that's in the same company, else its shop orders team (eCommerce >
        Orders Assignment). Without this, a website belonging to another
        company than the default lead team refused every request (found
        live on djembass.com, 2026-11-16)."""
        website = request.website.sudo()
        if website.gig_booking_team_id:
            return website.gig_booking_team_id
        company = website.company_id
        for team in (website.crm_default_team_id, getattr(website, 'salesteam_id', None)):
            if team and (not team.company_id or team.company_id == company):
                return team
        return request.env['crm.team'].sudo().search([
            ('company_id', 'in', [company.id, False]), ('use_opportunities', '=', True)], limit=1)


class GigPortal(CustomerPortal):
    """The client's events in the portal: the list, and one event's home."""

    def _gig_domain(self):
        partner = request.env.user.partner_id.commercial_partner_id
        return [('partner_id', 'child_of', partner.ids), ('is_gig', '=', True), ('state', 'in', ('sent', 'sale'))]

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'gig_count' in counters:
            Order = request.env['sale.order']
            values['gig_count'] = Order.search_count(self._gig_domain()) if Order.has_access('read') else 0
        return values

    def _gig_order(self, order_id, access_token):
        """The gig, or nothing when this visitor may not see it."""
        try:
            order = self._document_check_access('sale.order', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return None
        return order if order.is_gig else None

    @http.route('/my/gigs', type='http', auth='user', website=True, sitemap=False)
    def portal_gigs(self, **kwargs):
        Order = request.env['sale.order']
        gigs = Order.search(self._gig_domain(), order='gig_date, id') if Order.has_access('read') else Order
        gigs = gigs.sudo()
        past = gigs.filtered(lambda o: o._gig_is_past())
        return request.render('sale_gig_booking.portal_gigs_page', {
            'upcoming': gigs - past, 'past': past.sorted('gig_date', reverse=True), 'page_name': 'gigs',
        })

    @http.route('/my/orders/<int:order_id>/event', type='http', auth='public', website=True, sitemap=False)
    def portal_gig(self, order_id, access_token=None, invited=None, **kwargs):
        gig = self._gig_order(order_id, access_token)
        if not gig:
            return request.redirect('/my')
        return self._render_gig(gig, access_token, invited=bool(invited))

    def _render_gig(self, gig, access_token, **values):
        return request.render('sale_gig_booking.portal_gig_page', {
            'gig': gig, 'access_token': access_token, 'page_name': 'gig',
            'steps': sorted(gig._gig_portal_steps(), key=lambda s: s['sequence']),
            'visitor': request.env.user._is_public(), **values,
        })

    @http.route('/my/orders/<int:order_id>/event/sign-in', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def portal_gig_invite(self, order_id, access_token=None, **kwargs):
        gig = self._gig_order(order_id, access_token)
        if not gig:
            return request.redirect('/my')
        error = gig._gig_invite_client()
        if error:
            return self._render_gig(gig, access_token, invite_error=error)
        return request.redirect(gig.get_portal_url(suffix='/event', query_string='&invited=1'))



class GigTimelinePortal(CustomerPortal):
    """The client's own event timeline, from their order in the portal,
    until the gig starts."""

    @http.route('/my/orders/<int:order_id>/timeline', type='http', auth='public', website=True,
                methods=['GET', 'POST'], sitemap=False)
    def portal_timeline(self, order_id, access_token=None, **post):
        try:
            order = self._document_check_access('sale.order', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if not order.is_gig:
            return request.redirect(order.get_portal_url())
        is_open = order._gig_client_edit_open()
        error = False
        if request.httprequest.method == 'POST':
            error = self._change_timeline(order, post) if is_open else _(
                "Your timeline is locked now that the event has started.")
            if not error:
                query = f'?access_token={access_token}' if access_token else ''
                return request.redirect(f'/my/orders/{order.id}/timeline{query}')
        return request.render('sale_gig_booking.portal_timeline_page', {
            'gig': order, 'access_token': access_token, 'open': is_open, 'error': error,
            'form': post if error else {}, 'lines': order.gig_timeline_ids, 'page_name': 'gig_timeline',
        })

    @http.route('/my/orders/<int:order_id>/timeline/import', type='http', auth='public', website=True,
                methods=['GET', 'POST'], sitemap=False)
    def portal_timeline_import(self, order_id, access_token=None, step=None, **post):
        """A planner's spreadsheet: read it, let the client check it, add it."""
        try:
            order = self._document_check_access('sale.order', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if not order.is_gig:
            return request.redirect(order.get_portal_url())
        query = f'?access_token={access_token}' if access_token else ''
        timeline = f'/my/orders/{order.id}/timeline{query}'
        if request.httprequest.method != 'POST' or not order._gig_client_edit_open():
            return request.redirect(timeline)
        values = {'gig': order, 'access_token': access_token, 'page_name': 'gig_timeline', 'error': False,
                  'replace': bool(post.get('replace')),
                  'mine': len(order.gig_timeline_ids.filtered('added_by_client'))}
        if step == 'save':
            rows = self._import_rows()
            error = self._save_import(order, rows, values['replace'])
            if not error:
                return request.redirect(timeline)
            values.update(rows=rows, error=error)
            return request.render('sale_gig_booking.portal_timeline_import_page', values)
        upload = post.get('file')
        try:
            if upload and getattr(upload, 'filename', ''):
                sheets = order._gig_sheets_from_file(upload.filename, upload.read(MAX_FILE + 1))
            elif (post.get('text') or '').strip():
                sheets = order._gig_sheets_from_text(post['text'])
            else:
                raise UserError(_("Choose a file, or paste your timeline."))
            values['rows'] = order._gig_read_timeline(sheets)
        except UserError as error:
            return request.render('sale_gig_booking.portal_timeline_page', {
                'gig': order, 'access_token': access_token, 'open': True, 'error': False, 'form': {},
                'import_error': str(error), 'import_text': post.get('text'),
                'lines': order.gig_timeline_ids, 'page_name': 'gig_timeline'})
        return request.render('sale_gig_booking.portal_timeline_import_page', values)

    def _import_rows(self):
        """The checked rows as the client left them."""
        form = request.httprequest.form
        ticked = set(form.getlist('add'))
        columns = zip(form.getlist('time'), form.getlist('moment'), form.getlist('note'))
        return [{'time': time.strip()[:20], 'moment': ' '.join(moment.split())[:80],
                 'note': ' '.join(note.split())[:120], 'add': str(index) in ticked, 'error': False}
                for index, (time, moment, note) in enumerate(list(columns)[:MAX_MOMENTS])]

    def _save_import(self, order, rows, replace):
        vals_list = []
        for row in rows:
            if not row['add']:
                continue
            if not row['time'] or not row['moment']:
                row['error'] = _("Add a time and what happens, or untick it.")
                continue
            hour, row['error'] = order._gig_read_time(row['time'])
            if not row['error']:
                vals_list.append({'order_id': order.id, 'hour': hour, 'moment': row['moment'],
                                  'note': row['note'], 'added_by_client': True})
        if any(row['error'] for row in rows):
            return _("Some times need another look. They're marked below.")
        if not vals_list:
            return _("Tick at least one moment to add.")
        old = order.gig_timeline_ids.filtered('added_by_client') if replace else order.gig_timeline_ids.browse()
        if len(order.gig_timeline_ids - old) + len(vals_list) > TIMELINE_LIMIT:
            return _("A timeline holds %s moments. Untick some, or replace what you added before.", TIMELINE_LIMIT)
        old.unlink()
        request.env['gig.timeline.line'].sudo().create(vals_list)
        return False

    def _change_timeline(self, order, post):
        Line = request.env['gig.timeline.line'].sudo()
        if post.get('remove'):
            line = Line.browse(int(post['remove'])).exists() if post['remove'].isdigit() else Line
            if line and line.order_id == order:
                line.unlink()
            return False
        moment = ' '.join((post.get('moment') or '').split())[:80]
        if not (post.get('time') or '').strip() or not moment:
            return _("Add a time and what happens then.")
        hour, error = order._gig_read_time(post['time'])
        if error:
            return error
        if len(order.gig_timeline_ids) >= TIMELINE_LIMIT:
            return _("Your timeline is full. Remove a moment to add another.")
        Line.create({
            'order_id': order.id, 'hour': hour, 'moment': moment,
            'note': ' '.join((post.get('note') or '').split())[:120], 'added_by_client': True,
        })
        return False
