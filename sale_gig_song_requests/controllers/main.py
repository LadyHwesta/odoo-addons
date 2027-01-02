# -*- coding: utf-8 -*-
import hashlib
from datetime import timedelta

from odoo import _, fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal

GUEST_LIMIT = 5            # requests per phone...
GUEST_WINDOW_MINUTES = 10  # ...in this many minutes
GIG_LIMIT = 500            # requests per gig in all
CLIENT_LIMIT = 200         # songs on the client's lists


def _clean(value, size):
    return ' '.join((value or '').split())[:size]


class SongRequests(http.Controller):

    def _gig(self, token):
        if not token or len(token) > 64:
            return request.env['sale.order']
        return request.env['sale.order'].sudo().search(
            [('song_request_token', '=', token), ('is_gig', '=', True)], limit=1)

    def _requester_key(self, order):
        ip = request.httprequest.remote_addr or ''
        return hashlib.sha256(f'{order.id}:{ip}'.encode()).hexdigest()[:16]

    @http.route('/gig/<string:token>/songs', type='http', auth='public', website=True,
                methods=['GET', 'POST'], sitemap=False)
    def song_request_page(self, token, **post):
        order = self._gig(token)
        if not order:
            raise request.not_found()
        values = {'order': order, 'token': token, 'open': order._song_requests_open(),
                  'sent': bool(post.get('sent')), 'error': False}
        if request.httprequest.method == 'POST' and values['open']:
            values['error'] = self._take_request(order, post)
            if not values['error']:
                return request.redirect(f'/gig/{token}/songs?sent=1')
            values['form'] = post
        return request.render('sale_gig_song_requests.song_request_page', values)

    def _take_request(self, order, post):
        """Store a guest's request; an error message if it can't be taken."""
        if post.get('website_url'):  # filled only by bots: the field is hidden
            return False
        song = _clean(post.get('song'), 120)
        if not song:
            return _("Which song would you like?")
        try:
            request.env['ir.http']._verify_request_recaptcha_token('song_request')
        except (UserError, ValidationError):
            return _("We couldn't check that you're not a robot. Please try again.")
        Request = request.env['gig.song.request'].sudo()
        key = self._requester_key(order)
        since = fields.Datetime.now() - timedelta(minutes=GUEST_WINDOW_MINUTES)
        if Request.search_count([('order_id', '=', order.id), ('requester_key', '=', key),
                                 ('create_date', '>=', since)]) >= GUEST_LIMIT:
            return _("You've sent a few already. Give the DJ a little while, then ask again.")
        if Request.search_count([('order_id', '=', order.id), ('kind', '=', 'request')]) >= GIG_LIMIT:
            return _("The request list is full for tonight.")
        Request.create({
            'order_id': order.id, 'kind': 'request', 'song': song,
            'artist': _clean(post.get('artist'), 120), 'requested_by': _clean(post.get('name'), 60),
            'requester_key': key,
        })
        return False


class SongListPortal(CustomerPortal):

    @http.route('/my/orders/<int:order_id>/music', type='http', auth='public', website=True,
                methods=['GET', 'POST'], sitemap=False)
    def portal_music(self, order_id, access_token=None, **post):
        try:
            order = self._document_check_access('sale.order', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if not order.is_gig:
            return request.redirect(order.get_portal_url())
        is_open = order._song_lists_open()
        error = False
        if request.httprequest.method == 'POST':
            query = f'?access_token={access_token}' if access_token else ''
            if post.get('guests'):
                self._answer_guests(order, post)
                return request.redirect(f'/my/orders/{order.id}/music{query}#guests')
            if not is_open:
                error = _("Your lists are locked now that the gig has started.")
            else:
                error = self._change_lists(order, post)
            if not error:
                return request.redirect(f'/my/orders/{order.id}/music{query}')
        return request.render('sale_gig_song_requests.portal_music_page', {
            'gig': order, 'access_token': access_token, 'open': is_open, 'error': error,
            # What needs an answer first, then the newest.
            'guest_songs': order.song_guest_ids.sorted(
                lambda r: (r.host_state == 'waiting' and r.state == 'new', r.create_date, r.id), reverse=True),
            'answers_open': order._song_answers_open(), 'requests_open': order._song_requests_open(),
            'must': order.song_must_ids, 'never': order.song_never_ids,
            'page_name': 'music',
        })

    @http.route('/my/orders/<int:order_id>/song-card', type='http', auth='public', website=True, sitemap=False)
    def portal_song_card(self, order_id, access_token=None, **kwargs):
        """The QR card for the tables, for the client to print."""
        try:
            order = self._document_check_access('sale.order', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if not order.is_gig or not order._song_requests_open():
            return request.redirect(order.get_portal_url(suffix='/music'))
        pdf, _type = request.env['ir.actions.report'].sudo()._render_qweb_pdf(
            'sale_gig_song_requests.action_report_song_card', order.ids)
        return request.make_response(pdf, headers=[
            ('Content-Type', 'application/pdf'), ('Content-Length', len(pdf)),
            ('Content-Disposition', http.content_disposition('Song request card.pdf'))])

    def _answer_guests(self, order, post):
        """The client's yes or no to a guest's request, or to all of them."""
        if not order._song_answers_open():
            return
        if post['guests'] == 'auto':
            order.song_requests_auto_approve = bool(post.get('auto'))
            order.song_guest_ids._host_auto_approve()
            return
        for answer in ('approved', 'declined', 'waiting'):
            line_id = post.get(answer) or ''
            if line_id.isdigit():
                order.song_guest_ids.filtered(
                    lambda r: r.id == int(line_id) and r.state == 'new').host_state = answer

    def _change_lists(self, order, post):
        Request = request.env['gig.song.request'].sudo()
        if post.get('remove'):
            line = Request.browse(int(post['remove'])).exists() if post['remove'].isdigit() else Request
            if line and line.order_id == order and line.kind in ('must_play', 'do_not_play'):
                line.unlink()
            return False
        kind = post.get('kind')
        song = _clean(post.get('song'), 120)
        if kind not in ('must_play', 'do_not_play') or not song:
            return _("Add a song title.")
        if len(order.song_must_ids) + len(order.song_never_ids) >= CLIENT_LIMIT:
            return _("Your lists are full. Remove a song to add another.")
        Request.create({
            'order_id': order.id, 'kind': kind, 'song': song,
            'artist': _clean(post.get('artist'), 120), 'note': _clean(post.get('note'), 80),
            'requested_by': order.partner_id.name,
        })
        return False
