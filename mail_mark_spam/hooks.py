# -*- coding: utf-8 -*-

DEFAULT_MODELS = ('crm.lead', 'helpdesk.ticket')


def post_init_hook(env):
    """Leads and Helpdesk tickets get the buttons straight away, when installed."""
    env['mail.spam.report']._set_spam_models([name for name in DEFAULT_MODELS if name in env])


def uninstall_hook(env):
    """The buttons call methods this module adds, so they go with it."""
    env['ir.actions.server'].sudo().with_context(active_test=False).search(
        [('mark_spam_action', '!=', False)]).unlink()
