import { patch } from '@web/core/utils/patch';
import { rpc } from '@web/core/network/rpc';
import { _t } from '@web/core/l10n/translation';
import { ExpressCheckout } from '@payment/interactions/express_checkout';

// How long to keep asking after an express payment (Apple Pay, Google Pay)
// starts. On success the page moves on to the payment status page; on a
// decline the payment sheet just closes, and the decline reaches Odoo by
// webhook a few seconds later.
const POLL_EVERY_MS = 2000;
const POLL_FOR_MS = 60000;

patch(ExpressCheckout.prototype, {
    _prepareTransactionRouteParams(providerId) {
        const params = super._prepareTransactionRouteParams(...arguments);
        this._watchForFailedPayment();
        return params;
    },

    _watchForFailedPayment() {
        clearTimeout(this._failedPaymentTimer);
        this._removeFailedPaymentNotice();
        const until = Date.now() + POLL_FOR_MS;
        const check = async () => {
            let result = {};
            try {
                result = await this.waitFor(rpc('/shop/payment/failed_notice', {}));
            } catch {
                // A network hiccup: try again on the next tick.
            }
            if (this.isDestroyed) {
                return;
            }
            if (result.message) {
                this._showFailedPaymentNotice(result.message);
            } else if (Date.now() < until) {
                this._failedPaymentTimer = this.waitForTimeout(check, POLL_EVERY_MS);
            }
        };
        this._failedPaymentTimer = this.waitForTimeout(check, POLL_EVERY_MS);
    },

    _removeFailedPaymentNotice() {
        document.querySelectorAll('.o_payment_failed_notice').forEach((el) => el.remove());
    },

    _showFailedPaymentNotice(message) {
        this._removeFailedPaymentNotice();
        const notice = document.createElement('div');
        notice.className = 'o_payment_failed_notice alert alert-danger mt-2';
        notice.setAttribute('role', 'alert');
        const title = document.createElement('h4');
        title.textContent = _t("Your payment didn't go through");
        const reason = document.createElement('p');
        reason.className = 'mb-1';
        reason.textContent = message;
        const next = document.createElement('p');
        next.className = 'mb-0';
        next.textContent = _t(
            "You haven't been charged. Please try again with another card or payment method, "
            + "or contact us if it keeps happening."
        );
        notice.append(title, reason, next);
        this.el.before(notice);
        notice.scrollIntoView({ behavior: 'smooth', block: 'center' });
    },
});
