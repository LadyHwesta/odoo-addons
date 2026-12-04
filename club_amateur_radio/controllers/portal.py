# -*- coding: utf-8 -*-
from odoo.addons.club_membership.controllers.portal import ClubPortal


class AmateurRadioClubPortal(ClubPortal):
    """/my/club also shows the member's licence and evacuation zone; a
    licence about to expire counts as needing attention."""

    def _club_attention_count(self, partner):
        return super()._club_attention_count(partner) + (1 if partner.ham_license_expiring_soon else 0)

    def _club_portal_values(self, partner):
        values = super()._club_portal_values(partner)
        values["license_class_label"] = self._selection_label(partner, "ham_license_class")
        return values
