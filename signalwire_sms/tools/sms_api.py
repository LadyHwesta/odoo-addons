# -*- coding: utf-8 -*-
import logging

from odoo import _
from odoo.exceptions import UserError

from odoo.addons.signalwire_voip.models.signalwire_api import SignalWireAPIError
from odoo.addons.sms.tools.sms_api import SmsApiBase

_logger = logging.getLogger(__name__)


class SmsApiSignalWire(SmsApiBase):
    """Sends Odoo's own texts (``sms.sms``) from the company's number."""

    def _send_sms_batch(self, messages, delivery_reports_url=False):
        # sudo: anyone allowed to send Odoo's texts may, without access to the
        # phone system itself.
        number = self.company.sudo().signalwire_sms_number_id
        return [
            self._send_one(number, info['number'], message.get('content') or '', info['uuid'])
            for message in messages
            for info in message.get('numbers') or []
        ]

    def _send_one(self, number, to, body, uuid):
        """One result in the form Odoo expects. A failure is reported, never
        raised: an error here would undo the record of texts already sent."""
        from ..models.signalwire_phone_number import OptedOutError, TextNumberError
        if not to:
            return {'uuid': uuid, 'state': 'sms_number_missing'}
        try:
            number.send_sms(to, body, odoo_sms_uuid=uuid)
        except OptedOutError as exc:
            return {'uuid': uuid, 'state': 'not_allowed', 'failure_reason': str(exc)}
        except TextNumberError as exc:
            return {'uuid': uuid, 'state': 'wrong_number_format', 'failure_reason': str(exc)}
        except (SignalWireAPIError, UserError) as exc:
            _logger.warning("SignalWire: text %s not sent: %s", uuid, exc)
            state = 'rejected' if getattr(exc, 'status', None) else 'server_error'
            return {'uuid': uuid, 'state': state, 'failure_reason': str(exc)}
        return {'uuid': uuid, 'state': 'success'}

    def _get_sms_api_error_messages(self):
        return {
            **super()._get_sms_api_error_messages(),
            'not_allowed': _("This contact has opted out of texts (replied STOP)."),
            'rejected': _("The phone service refused this text."),
            'server_error': _("The phone service couldn't be reached."),
            'sms_number_missing': _("There's no phone number to text."),
            'wrong_number_format': _("That isn't a phone number we can text."),
        }
