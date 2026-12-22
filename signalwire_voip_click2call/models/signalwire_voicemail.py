# -*- coding: utf-8 -*-
import logging
from urllib.parse import urlsplit

import requests
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

AUDIO_MIMETYPES = {'mp3': 'audio/mpeg', 'wav': 'audio/x-wav'}


class SignalWireVoicemail(models.Model):
    """A voicemail left when a call fell all the way through the
    fallback chain (softphone -> forward -> ring group, whichever of
    those are configured) with nobody picking up. Its own mail.thread
    carries the recording + an activity for the intended agent
    regardless of whether the caller could be matched to a contact;
    if they can be, the same message also gets cross-posted to that
    contact's own chatter, same convention as signalwire_sms's own
    message logging.

    Self-service "full control" for the owning user: an ir.rule (see
    security/signalwire_voicemail_security.xml) scopes a plain
    internal user to their own records with real read/write/unlink,
    so they can mark read/unread, listen, and delete without any
    admin involvement - only signalwire.voicemail.system (managers)
    can see everyone's.
    """
    _name = 'signalwire.voicemail'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Voicemail'
    _order = 'create_date desc'
    _rec_name = 'from_number'

    phone_number_id = fields.Many2one('signalwire.phone_number', required=True, ondelete='cascade')
    user_id = fields.Many2one(
        'res.users', ondelete='cascade', default=False,
        help="Who this voicemail was left for - set for a personal "
             "voicemail box, unset for a call group's own shared one "
             "(see call_group_id instead). Exactly one of the two is "
             "always set, enforced below. The explicit default=False "
             "(same as leaving it unset would give anyway) matters "
             "for real: Odoo's own _validate_fields() only runs a "
             "constrains method for fields that were actually part of "
             "a create() call's resolved values - without an explicit "
             "default here, creating a record naming neither field at "
             "all would silently skip _check_owner below entirely.")
    call_group_id = fields.Many2one(
        'signalwire.call.group', ondelete='cascade', default=False,
        help="Which call group's own shared voicemail box this "
             "belongs to - set instead of user_id for a group mailbox. "
             "See user_id's own help for why default=False is here.")
    from_number = fields.Char(required=True)
    duration = fields.Integer(help="Seconds.")
    recording_attachment_id = fields.Many2one('ir.attachment', readonly=True)
    recording_download_url = fields.Char(
        compute='_compute_recording_download_url',
        help="Plain relative URL for inline playback in the backend - "
             "kept as a separate computed field rather than making JS "
             "resolve the ir.attachment relation itself.")
    recording_url = fields.Char(
        readonly=True,
        help="Where the phone service keeps the recording; used to match "
             "its transcript to this voicemail.")
    partner_id = fields.Many2one(
        'res.partner',
        help="The contact whose phone number matches the caller's, if any.")
    is_read = fields.Boolean(default=False)
    transcription_status = fields.Selection(
        [('none', 'Not Requested'), ('pending', 'Pending'),
         ('completed', 'Completed'), ('failed', 'Failed')],
        default='none', required=True,
        help="'Pending' means the recording was sent for transcription "
             "and the transcript hasn't come back yet.")
    transcription_text = fields.Text(readonly=True)

    @api.constrains('user_id', 'call_group_id')
    def _check_owner(self):
        for voicemail in self:
            if bool(voicemail.user_id) == bool(voicemail.call_group_id):
                raise ValidationError(_(
                    "A voicemail belongs to either a user or a call group, "
                    "never both and never neither."))

    @api.model
    def _fetch_recording(self, server, recording_url):
        """Download a recording with the project's credentials. Returns
        (bytes, mimetype, extension), or None (logged) on failure.

        SignalWire sends RecordingUrl in two shapes: a direct file link
        that already ends in its extension (files.signalwire.com/...wav),
        which must be fetched as is (adding .mp3 gets a 403), and the
        older compatibility-API link with no extension, which serves
        MP3 when .mp3 is added.
        """
        path = urlsplit(recording_url).path
        extension = path.rsplit('.', 1)[-1].lower() if '.' in path.rsplit('/', 1)[-1] else ''
        url = recording_url if extension else f'{recording_url}.mp3'
        try:
            resp = requests.get(
                url, auth=(server.project_id, server.api_token), timeout=30)
        except requests.RequestException:
            _logger.exception("SignalWire: could not fetch voicemail recording %s", url)
            return None
        if not resp.ok:
            _logger.warning(
                "SignalWire: voicemail recording fetch got HTTP %s (%s)",
                resp.status_code, url)
            return None
        extension = extension or 'mp3'
        mimetype = AUDIO_MIMETYPES.get(extension, 'application/octet-stream')
        return resp.content, mimetype, extension

    def _attach_recording(self, audio, mimetype, extension):
        """Store the recording as an attachment linked to this voicemail:
        an unlinked attachment can only be opened by its creator or an
        admin, so the mailbox owner couldn't play it."""
        self.ensure_one()
        self.recording_attachment_id = self.env['ir.attachment'].sudo().create({
            'name': f'Voicemail from {self.from_number}.{extension}',
            'type': 'binary', 'raw': audio, 'mimetype': mimetype,
            'res_model': self._name, 'res_id': self.id,
        })

    caller_blocked = fields.Boolean(
        compute='_compute_caller_blocked',
        help="This caller's number is on the Blocked Callers list.")

    def _compute_caller_blocked(self):
        Blocked = self.env['signalwire.blocked_caller'].sudo()
        for voicemail in self:
            voicemail.caller_blocked = bool(Blocked._find(voicemail.from_number))

    def action_block_caller(self):
        """Put this voicemail's caller on the Blocked Callers list, so
        their next calls are refused before they ring."""
        Blocked = self.env['signalwire.blocked_caller']
        for number in set(self.mapped('from_number')):
            if Blocked.sudo()._find(number):
                continue
            if len(''.join(filter(str.isdigit, number or ''))) < 7:
                raise ValidationError(_(
                    "This caller didn't send a phone number, so they can't be "
                    "blocked. Turn on Robot Check on the phone number instead."))
            Blocked.create({
                'phone_number': number,
                'note': _("Blocked from a voicemail"),
            })
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("Blocked. Calls from this number will be refused."),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _compute_recording_download_url(self):
        for voicemail in self:
            voicemail.recording_download_url = (
                f'/web/content/{voicemail.recording_attachment_id.id}?download=false'
                if voicemail.recording_attachment_id else False)

    def _notify_systray(self):
        """Ping each affected user's own bus channel so the voicemail
        systray (see this module's static/src/) refreshes instantly
        instead of on its own next poll - same "user._bus_send via
        res.users' own _bus_channel -> partner" mechanism core's own
        mail.activity systray badge already relies on.
        """
        for user in self.mapped('user_id'):
            user._bus_send('signalwire_voicemail/updated', {})

    def action_mark_read(self):
        self.write({'is_read': True})
        self._notify_systray()

    def action_mark_unread(self):
        self.write({'is_read': False})
        self._notify_systray()

    @api.model
    def get_systray_data(self):
        """Everything the voicemail systray dropdown needs for the
        current user in one round trip: the unread count (for the
        badge) and a short preview list (caller, duration, transcript
        snippet if one's ready, a playable recording URL) - enough for
        someone to decide whether to open the full record at all.
        """
        unread = self.search([('user_id', '=', self.env.uid), ('is_read', '=', False)])
        preview = unread[:5]
        return {
            'count': len(unread),
            'voicemails': [{
                'id': voicemail.id,
                'from_number': voicemail.from_number,
                'partner_name': voicemail.partner_id.name or False,
                'duration': voicemail.duration,
                'transcription_status': voicemail.transcription_status,
                'transcription_text': voicemail.transcription_text,
                'recording_download_url': voicemail.recording_download_url,
            } for voicemail in preview],
        }

    def _log_and_notify(self):
        """Cross-post to the matched contact's chatter (if any) either
        way, then either the personal or the shared-mailbox notice
        below - a personal voicemail schedules a guaranteed "return
        this call" activity for that one user (unchanged behavior); a
        call group's own shared mailbox deliberately does not - a
        group has no single natural owner for a personal activity the
        way a directly-routed user does, so the message just posts to
        the group's own chatter (any member can see it there, and via
        this model's own list, per the ir.rule scoping group members
        to their own group's records).
        """
        for voicemail in self:
            attachments = voicemail.recording_attachment_id.ids
            body = _(
                "Voicemail from %(number)s (%(duration)ss)",
                number=voicemail.from_number, duration=voicemail.duration)
            voicemail.message_post(body=body, attachment_ids=attachments)
            if voicemail.partner_id:
                voicemail.partner_id.message_post(body=body, attachment_ids=attachments)
            if voicemail.call_group_id:
                voicemail.call_group_id.message_post(body=body, attachment_ids=attachments)
            else:
                voicemail.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=voicemail.user_id.id,
                    summary=_("Return voicemail from %(number)s", number=voicemail.from_number),
                    note=body)
        self._notify_systray()

    def _log_transcription(self, status, text):
        """Called by the transcribeCallback webhook once SignalWire
        finishes (or fails) transcribing the recording - posts the
        transcript to chatter (same places the original voicemail
        notice went) and folds it into the still-open "return this
        call" activity's own note, so a user scanning the Activities
        systray sees the transcript without opening anything.
        """
        self.ensure_one()
        self.write({
            'transcription_status': status,
            'transcription_text': text or False,
        })
        if status == 'completed' and text:
            # `text` is free-form speech-to-text output, not trusted
            # input - built via Markup's own % so it (and the
            # translated label) get HTML-escaped, not concatenated in
            # raw and posted straight into an Html field.
            body = Markup("%s %s") % (_("Transcript:"), text)
            self.message_post(body=body)
            if self.partner_id:
                self.partner_id.message_post(body=body)
            if self.activity_ids:
                addition = Markup("<br/>%s") % body
                self.activity_ids.write({'note': (self.activity_ids[0].note or '') + addition})
        self._notify_systray()
