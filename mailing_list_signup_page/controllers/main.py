# -*- coding: utf-8 -*-
import logging
import time

from odoo import http, tools
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from odoo.addons.mailing_list_welcome.controllers.main import WelcomeMassMailController
from odoo.addons.website_mass_mailing.controllers.main import MassMailController

_logger = logging.getLogger(__name__)

# Wrong kiosk PINs allowed per session before a pause.
PIN_TRIES = 5
PIN_PAUSE = 300  # seconds


def kiosk_path(slug):
    """The kiosk lives under /odoo, the installed app's scope: there the app
    keeps it full screen, where any other address opens a browser view over
    the app with its own close, share and open-in-browser buttons."""
    return f'/odoo/signup-kiosk/{slug}'


class MailingListSignupPage(http.Controller):

    @staticmethod
    def _signup_list(slug):
        mailing_list = request.env['mailing.list'].sudo().search([
            ('signup_page_slug', '=', slug), ('is_public', '=', True)], limit=1)
        if not mailing_list:
            raise request.not_found()
        return mailing_list

    @http.route('/join/<string:slug>', type='http', auth='public', website=True,
                sitemap=False, methods=['GET', 'POST'])
    def signup_page(self, slug, **post):
        if post.get('kiosk'):
            # The oldest kiosk address (?kiosk=1).
            return self.signup_kiosk_old(slug, **post)
        return self._signup(slug, kiosk=False, **self._form_fields(post))

    @http.route('/join/<string:slug>/kiosk', type='http', auth='public', website=True,
                sitemap=False, methods=['GET', 'POST'])
    def signup_kiosk_old(self, slug, **post):
        """Earlier kiosk addresses: move to the one inside the app's scope."""
        if request.httprequest.method == 'GET':
            self._signup_list(slug)
            return request.redirect(kiosk_path(slug) + ('?thanks=1' if post.get('thanks') else ''))
        return self._signup(slug, kiosk=True, **self._form_fields(post))

    @http.route('/odoo/signup-kiosk/<string:slug>', type='http', auth='public', website=True,
                sitemap=False, methods=['GET', 'POST'])
    def signup_kiosk(self, slug, **post):
        return self._signup(slug, kiosk=True, **self._form_fields(post))

    @staticmethod
    def _form_fields(post):
        """What the visitor sent, minus what the address decides. 2026-12-09: the
        kiosk form still sent kiosk=1 from the ?kiosk=1 days, and every kiosk
        signup failed with "multiple values for keyword argument 'kiosk'"."""
        return {key: value for key, value in post.items()
                if key not in ('kiosk', 'exit_error')}

    @http.route('/odoo/signup-kiosk/<string:slug>/exit', type='http', auth='public', website=True,
                sitemap=False, methods=['POST'])
    def signup_kiosk_exit(self, slug, pin='', **post):
        """Leave the kiosk: the signed-in person's kiosk PIN, checked here on
        the server, then back into Odoo. Nobody signed in, nothing to leave to."""
        self._signup_list(slug)
        user = request.env.user
        kiosk_url = kiosk_path(slug)
        if user._is_public():
            return request.redirect(kiosk_url)
        if not user.signup_kiosk_pin_set:
            return request.redirect('/odoo')
        now = time.time()
        fails = [t for t in request.session.get('signup_kiosk_fails', []) if now - t < PIN_PAUSE]
        if len(fails) >= PIN_TRIES:
            return self._signup(slug, kiosk=True, exit_error=request.env._(
                "Too many wrong PINs. Wait a few minutes and try again."))
        if user._check_signup_kiosk_pin((pin or '').strip()):
            request.session.pop('signup_kiosk_fails', None)
            return request.redirect('/odoo')
        request.session['signup_kiosk_fails'] = fails + [now]
        return self._signup(slug, kiosk=True, exit_error=request.env._("That PIN isn't right."))

    def _after_signup(self, mailing_list, name, email, kiosk, new):
        """Hook for other modules, after someone signs up (`new`: not on the
        list before). Mailing List Signup Page: CRM makes a lead here."""

    def _signup(self, slug, kiosk, exit_error=False, **post):
        mailing_list = self._signup_list(slug)
        form_url = kiosk_path(slug) if kiosk else f'/join/{slug}'
        values = {
            'mailing_list': mailing_list,
            'kiosk': kiosk,
            'kiosk_exit': kiosk and not request.env.user._is_public(),
            'exit_url': kiosk_path(slug) + '/exit',
            'exit_error': exit_error,
            'form_url': form_url,
            'thanks': False,
            'error': False,
            'name': '',
            'email': '',
        }
        if request.httprequest.method == 'GET' or exit_error:
            values['thanks'] = bool(post.get('thanks')) and not exit_error
            return request.render('mailing_list_signup_page.signup_page', values)

        name = (post.get('name') or '').strip()[:128]
        email = (post.get('email') or '').strip()[:254]
        thanks_url = f'{form_url}?thanks=1'
        if post.get('nickname'):
            # Only a bot fills in the hidden field: look the same, do nothing.
            return request.redirect(thanks_url)
        values.update(name=name, email=email)
        try:
            request.env['ir.http']._verify_request_recaptcha_token('mailing_list_signup')
        except (UserError, ValidationError) as e:
            values['error'] = str(e)
            return request.render('mailing_list_signup_page.signup_page', values)
        normalized = tools.email_normalize(email)
        if not normalized:
            values['error'] = request.env._("That email address doesn't look right. Could you check it?")
            return request.render('mailing_list_signup_page.signup_page', values)

        was_subscribed = bool(WelcomeMassMailController._welcome_subscription(mailing_list, normalized))
        refused = MassMailController.subscribe_to_newsletter(
            'email', normalized, mailing_list.id, 'email', address_name=name or None)
        if refused:
            raise request.not_found()
        try:
            with request.env.cr.savepoint():
                self._after_signup(mailing_list, name, normalized, kiosk, not was_subscribed)
        except Exception:
            # The signup itself worked; nothing added on top may undo it.
            _logger.exception("After-signup step for mailing list %s failed", mailing_list.id)
        if kiosk:
            # Odoo remembers the last signup in the visitor's session and would show
            # the next person "already subscribed": forget it on a shared device.
            request.session.pop('mass_mailing_email', None)
        welcome = mailing_list.welcome_mailing_id
        if welcome and not was_subscribed:
            subscription = WelcomeMassMailController._welcome_subscription(mailing_list, normalized)
            if subscription:
                try:
                    welcome.sudo()._send_welcome(subscription.contact_id)
                except Exception:
                    # The signup itself worked; a welcome email problem mustn't undo it.
                    _logger.exception("Welcome email for mailing list %s failed", mailing_list.id)
        return request.redirect(thanks_url)
