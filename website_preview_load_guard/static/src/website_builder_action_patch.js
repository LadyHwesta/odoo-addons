/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { WebsiteBuilderClientAction } from "@website/client_actions/website_preview/website_builder_action";

patch(WebsiteBuilderClientAction.prototype, {
    setIframeLoaded() {
        super.setIframeLoaded();
        const resolveIframeLoaded = this.resolveIframeLoaded;
        this.resolveIframeLoaded = () => {
            // Core clears this frame's root element, which isn't there while it's loading
            const fallbackDoc = this.iframefallback.el?.contentDocument;
            if (fallbackDoc && !fallbackDoc.documentElement) {
                fallbackDoc.append(fallbackDoc.createElement("html"));
            }
            resolveIframeLoaded();
        };
    },
});
