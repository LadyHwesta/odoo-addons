import {advanceTime, describe, expect, test} from "@odoo/hoot";
import {
    ICE_SETTLE_MS,
    finishIceGatheringEarly,
    hasRelay,
    withEarlyIceGathering,
} from "@signalwire_voip_click2call/services/voip_agent_turn.esm";

describe.current.tags("headless");

const STUN = {urls: "stun:stun.example.com:3478"};
const TURN = {urls: ["turn:203.0.113.4:3478?transport=udp"]};
const withServers = (...iceServers) => ({peerConnectionConfiguration: {iceServers}});

function makeHandler() {
    const peerConnection = new EventTarget();
    return {
        peerConnection,
        iceGatheringComplete: () => expect.step("send"),
        find(type) {
            const event = new Event("icecandidate");
            event.candidate = type && {
                candidate: `candidate:1 1 UDP 1 192.0.2.1 5000 typ ${type}`,
            };
            peerConnection.dispatchEvent(event);
        },
    };
}

test("a relay is recognised in the server list", () => {
    expect(hasRelay(withServers(STUN))).toBe(false);
    expect(hasRelay(withServers(STUN, TURN))).toBe(true);
    expect(hasRelay(undefined)).toBe(false);
});

test("without a relay the call goes out once the public address is known", async () => {
    const handler = makeHandler();
    withEarlyIceGathering(() => handler)({}, withServers(STUN));
    handler.find("host");
    await advanceTime(ICE_SETTLE_MS * 2);
    expect.verifySteps([]);
    handler.find("srflx");
    expect.verifySteps([]);
    handler.find("srflx");
    await advanceTime(ICE_SETTLE_MS);
    expect.verifySteps(["send"]);
});

test("with a relay the call waits for the relay's route", async () => {
    const handler = makeHandler();
    withEarlyIceGathering(() => handler)({}, withServers(STUN, TURN));
    handler.find("srflx");
    await advanceTime(ICE_SETTLE_MS * 2);
    expect.verifySteps([]);
    handler.find("relay");
    await advanceTime(ICE_SETTLE_MS);
    expect.verifySteps(["send"]);
});

test("the end-of-list event is ignored", async () => {
    const handler = makeHandler();
    finishIceGatheringEarly(handler, "srflx");
    handler.find(null);
    await advanceTime(ICE_SETTLE_MS * 2);
    expect.verifySteps([]);
});
