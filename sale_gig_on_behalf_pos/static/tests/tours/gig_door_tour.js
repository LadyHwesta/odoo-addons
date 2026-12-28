import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as ReceiptScreen from "@point_of_sale/../tests/pos/tours/utils/receipt_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as EventTourUtils from "@pos_event/../tests/tours/utils/event_tour_utils";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("gig_door_cash", {
    steps: () =>
        [
            Chrome.startPoS(),
            // The organizer counts their own drawer.
            { trigger: ".modal:not(:has(.opening-cash-section))" },
            Dialog.confirm("Open Register"),
            ProductScreen.clickDisplayedProduct("River Theater Club at The Barn"),
            EventTourUtils.increaseQuantityOfTicket("General"),
            EventTourUtils.increaseQuantityOfTicket("General"),
            Dialog.confirm(),
            ProductScreen.totalAmountIs("50.00"),
            ProductScreen.clickPayButton(),
            PaymentScreen.clickPaymentMethod("Cash (kept by organizer)"),
            PaymentScreen.enterPaymentLineAmount("Cash (kept by organizer)", "60", true, {
                change: "10.00",
            }),
            PaymentScreen.clickValidate(),
            ReceiptScreen.isShown(),
            ReceiptScreen.clickNextOrder(),
            Chrome.clickMenuOption("Close Register"),
            { trigger: ".modal .o_gig_cash_report" },
            { trigger: ".modal:not(:has(.cash-input))" },
        ].flat(),
});
