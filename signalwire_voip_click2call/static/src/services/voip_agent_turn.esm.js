/** @odoo-module **/
import {VoipAgent} from "@voip_oca/services/voip_agent_service.esm";
import {patch} from "@web/core/utils/patch";

/* voip_oca's own agentConfig only ever configures SIP.js's default
 * STUN server - no TURN relay. Confirmed live 2026-09-20: a real
 * SignalWire outbound-PSTN call reliably failed with a SIP 480 /
 * cause=804 "MEDIA_TIMEOUT" without one - STUN alone wasn't enough to
 * establish the media path on the network tested against.
 *
 * Fetches a short-lived, HMAC-derived TURN credential from our own
 * backend (res.users.get_signalwire_turn_credentials) fresh on every
 * outbound call attempt, rather than once when the softphone first
 * connects - a softphone can stay connected in an open browser tab
 * for far longer than a short-lived credential's TTL, so caching one
 * at connect time meant every call placed after that TTL elapsed
 * silently used an expired credential (confirmed live: eturnal logged
 * "credentials expired" and TURN allocation failed, even though the
 * SDP correctly offered relay candidates). SIP.js reads
 * userAgent.configuration.sessionDescriptionHandlerFactoryOptions
 * fresh for each new session's own SDH setup (confirmed by reading
 * SIP.js's own source), so mutating it directly on the live agent
 * right before each call is enough - no need to reconstruct the
 * UserAgent itself.
 */

/* SIP.js sends the call only once the browser has finished looking for every
 * network route, or the timeout fires. One unreachable server (a relay that
 * is down) or an extra network card (a VPN) is enough to use up the whole
 * timeout on every call. What the call needs is the best kind of route on
 * offer: the relay's when there is one, else our public address. So stop
 * waiting shortly after the first of those arrives; the short pause lets
 * the others that come at the same moment in.
 */
export const ICE_SETTLE_MS = 300;
export const ICE_TIMEOUT_WITH_RELAY_MS = 10000;
export const ICE_TIMEOUT_WITHOUT_RELAY_MS = 3000;

export function hasRelay(options) {
    const servers = options?.peerConnectionConfiguration?.iceServers || [];
    return servers.some((server) =>
        [server.urls].flat().some((url) => /^turns?:/.test(url))
    );
}

export function finishIceGatheringEarly(handler, wantedType) {
    let timer = null;
    handler.peerConnection?.addEventListener("icecandidate", ({candidate}) => {
        if (timer || !candidate?.candidate.includes(` typ ${wantedType}`)) {
            return;
        }
        timer = setTimeout(() => handler.iceGatheringComplete(), ICE_SETTLE_MS);
    });
    return handler;
}

export function withEarlyIceGathering(factory) {
    return (session, options) =>
        finishIceGatheringEarly(
            factory(session, options),
            hasRelay(options) ? "relay" : "srflx"
        );
}

patch(VoipAgent.prototype, {
    async connectAgent() {
        const result = await super.connectAgent(...arguments);
        // Incoming calls wait the same way, so this covers both.
        const configuration = this.agent?.configuration;
        if (configuration) {
            configuration.sessionDescriptionHandlerFactory = withEarlyIceGathering(
                configuration.sessionDescriptionHandlerFactory
            );
        }
        return result;
    },
    async call(params) {
        await this._refreshTurnCredentials();
        return super.call(params);
    },
    async _refreshTurnCredentials() {
        if (!this.agent) {
            return;
        }
        let turnCredentials = false;
        try {
            turnCredentials = await this.orm.call(
                "res.users",
                "get_signalwire_turn_credentials",
                []
            );
        } catch {
            turnCredentials = false;
        }
        const iceServers = [{urls: "stun:stun.l.google.com:19302"}];
        if (turnCredentials) {
            iceServers.push({
                urls: turnCredentials.urls,
                username: turnCredentials.username,
                credential: turnCredentials.credential,
            });
        }
        this.agent.configuration.sessionDescriptionHandlerFactoryOptions = {
            // SIP.js's own default (5000ms, confirmed by reading its
            // source) isn't always enough for a full TURN Allocate
            // handshake (unauthenticated request -> 401 challenge ->
            // authenticated retry, for both UDP and TCP) - confirmed
            // live: eturnal's own log showed the allocation succeeding
            // a moment too late to make it into the offer, which
            // SIP.js sends as soon as ICE gathering finishes or this
            // timeout fires, whichever comes first - there's no
            // separate mechanism to trickle a late candidate into an
            // already-sent SIP INVITE. Without a relay there is nothing slow
            // to wait for. Either way finishIceGatheringEarly() above usually
            // ends the wait long before this.
            iceGatheringTimeout: turnCredentials
                ? ICE_TIMEOUT_WITH_RELAY_MS
                : ICE_TIMEOUT_WITHOUT_RELAY_MS,
            peerConnectionConfiguration: {iceServers},
        };
    },
});
