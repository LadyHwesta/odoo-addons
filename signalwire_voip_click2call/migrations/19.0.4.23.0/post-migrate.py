# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Repair voicemails left before this version:

    - a recording that was saved but not linked to anything (only an admin
      could play it) is linked to its voicemail;
    - a recording that was never saved (SignalWire's direct .wav link got
      ".mp3" added and was refused) is downloaded again, if SignalWire
      still has it (failures are only logged).

    Either way the recording is added to the posts made with the voicemail
    (same transaction, so same create_date) on the voicemail, the caller's
    contact and the call group, which went out without it.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    Voicemail = env['signalwire.voicemail']
    unlinked = Voicemail.search([
        ('recording_attachment_id', '!=', False),
        ('recording_attachment_id.res_id', '=', False),
    ])
    for voicemail in unlinked:
        voicemail.recording_attachment_id.write(
            {'res_model': voicemail._name, 'res_id': voicemail.id})

    missing = Voicemail.search([
        ('recording_attachment_id', '=', False), ('recording_url', '!=', False),
    ])
    fetched = Voicemail
    for voicemail in missing:
        audio = Voicemail._fetch_recording(
            voicemail.phone_number_id.subproject_id.server_id, voicemail.recording_url)
        if audio:
            voicemail._attach_recording(*audio)
            fetched |= voicemail

    for voicemail in unlinked | fetched:
        attachment = voicemail.recording_attachment_id
        targets = [(voicemail._name, voicemail.id)]
        if voicemail.partner_id:
            targets.append(('res.partner', voicemail.partner_id.id))
        if voicemail.call_group_id:
            targets.append(('signalwire.call.group', voicemail.call_group_id.id))
        for model, res_id in targets:
            messages = env['mail.message'].search([
                ('model', '=', model), ('res_id', '=', res_id),
                ('body', 'ilike', 'Voicemail from'),
                ('create_date', '=', voicemail.create_date),
                ('attachment_ids', '=', False),
            ])
            messages.write({'attachment_ids': [(4, attachment.id)]})
