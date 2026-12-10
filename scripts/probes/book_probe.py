import asyncio
import json
import time
from decimal import Decimal

import httpx
import websockets

book = {"asks": {}, "bids": {}}
states = {}  # seqId -> (top5 bids, top5 asks)
ref5 = {}
refbbo = {}
rest = {}


def top(n=5):
    b = sorted(book["bids"].items(), key=lambda x: -Decimal(x[0]))[:n]
    a = sorted(book["asks"].items(), key=lambda x: Decimal(x[0]))[:n]
    return tuple((p, s) for p, s in b), tuple((p, s) for p, s in a)


def apply(d, snap):
    if snap:
        book["asks"].clear()
        book["bids"].clear()
    for side in ("asks", "bids"):
        for lv in d[side]:
            if Decimal(lv[1]) == 0:
                book[side].pop(lv[0], None)
            else:
                book[side][lv[0]] = lv[1]


async def ws_main(secs):
    async with websockets.connect("wss://ws.okx.com/ws/v5/public", ping_interval=None, max_size=2**24) as ws:
        await ws.send(
            json.dumps(
                {
                    "op": "subscribe",
                    "args": [{"channel": c, "instId": "BTC-USDT"} for c in ("books", "books5", "bbo-tbt")],
                }
            )
        )
        end = time.time() + secs
        while time.time() < end:
            j = json.loads(await ws.recv())
            if "event" in j:
                continue
            ch = j["arg"]["channel"]
            d = j["data"][0]
            if ch == "books":
                apply(d, j["action"] == "snapshot")
                states[d["seqId"]] = top(25)
            elif ch == "books5":
                ref5[d["seqId"]] = (
                    tuple((x[0], x[1]) for x in d["bids"]),
                    tuple((x[0], x[1]) for x in d["asks"]),
                )
            else:
                refbbo[d["seqId"]] = (
                    tuple((x[0], x[1]) for x in d["bids"]),
                    tuple((x[0], x[1]) for x in d["asks"]),
                )


async def rest_main(secs):
    async with httpx.AsyncClient(timeout=10) as c:
        end = time.time() + secs
        while time.time() < end:
            await asyncio.sleep(1.0)
            r = (
                await c.get(
                    "https://www.okx.com/api/v5/market/books", params={"instId": "BTC-USDT", "sz": "25"}
                )
            ).json()["data"][0]
            rest[r["seqId"]] = (
                tuple((x[0], x[1]) for x in r["bids"]),
                tuple((x[0], x[1]) for x in r["asks"]),
            )


async def main():
    await asyncio.gather(ws_main(60), rest_main(58))

    def cmp(ref, n):
        hit = ok = 0
        for s, (b, a) in ref.items():
            if s in states:
                hit += 1
                lb, la = states[s]
                ok += lb[:n] == b[:n] and la[:n] == a[:n]
        return len(ref), hit, ok

    print("books states", len(states))
    print("books5 (n,hit,match)", cmp(ref5, 5))
    print("bbo (n,hit,match)", cmp(refbbo, 1))
    print("rest25 (n,hit,match)", cmp(rest, 25))
    ks = sorted(states)
    print("rest seq inside ws range", sum(1 for s in rest if ks[0] <= s <= ks[-1]))


asyncio.run(main())
