import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { ClosePosPopup } from "@point_of_sale/app/components/popups/closing_popup/closing_popup";
import { OpeningControlPopup } from "@point_of_sale/app/components/popups/opening_control_popup/opening_control_popup";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";

patch(ClosePosPopup.prototype, {
    get hasOrganizerCash() {
        return this.pos.config.payment_method_ids.some((pm) => pm.gig_organizer_cash);
    },
    downloadCashReceived() {
        return this.report.doAction("sale_gig_on_behalf_pos.action_report_cash_received", [
            this.pos.session.id,
        ]);
    },
});

// The organizer counts their own drawer: only ask for your own opening cash.
patch(OpeningControlPopup.prototype, {
    get cashMethodCount() {
        return this.pos.config.payment_method_ids.filter(
            (pm) => pm.is_cash_count && !pm.gig_organizer_cash
        ).length;
    },
});

patch(OrderPaymentValidation.prototype, {
    async isOrderValid(isForceValidate) {
        if (
            this.order.isToInvoice() &&
            this.order.payment_ids.some((p) => p.payment_method_id.gig_organizer_cash)
        ) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("No invoice for this cash"),
                body: _t(
                    "The organizer keeps this cash, so the receipt is the customer's proof of payment. Turn off Invoice to continue."
                ),
            });
            return false;
        }
        return super.isOrderValid(...arguments);
    },
});
