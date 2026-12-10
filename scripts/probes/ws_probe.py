import asyncio
import json
import time

import websockets


async def run(url, args, secs, out):
    async with websockets.connect(url, ping_interval=None, max_size=2**24) as ws:
        await ws.send(json.dumps({"id": "1", "op": "subscribe", "args": args}))
        end = time.time() + secs
        while time.time() < end:
            try:
                m = await asyncio.wait_for(ws.recv(), timeout=20)
            except TimeoutError:
                await ws.send("ping")
                continue
            out.append((time.time_ns(), m))


async def main():
    trades, books = [], []
    await asyncio.gather(
        run(
            "wss://ws.okx.com:8443/ws/v5/business",
            [{"channel": "trades-all", "instId": "BTC-USDT"}],
            40,
            trades,
        ),
        run(
            "wss://ws.okx.com:8443/ws/v5/public",
            [{"channel": "books", "instId": "BTC-USDT"}, {"channel": "trades", "instId": "BTC-USDT"}],
            40,
            books,
        ),
    )
    print("business msgs", len(trades))
    print(trades[0][1][:300])
    print(trades[1][1][:400] if len(trades) > 1 else "")
    ids = []
    lat = []
    for t, m in trades:
        if m == "pong":
            continue
        j = json.loads(m)
        for d in j.get("data", []):
            ids.append(int(d["tradeId"]))
            lat.append(t / 1e6 - int(d["ts"]))
    gaps = sum(1 for a, b in zip(ids, ids[1:]) if b != a + 1)
    print(
        "trades-all n",
        len(ids),
        "gaps",
        gaps,
        "range",
        ids[:1],
        ids[-1:],
        "per-msg data lens",
        sorted(set(len(json.loads(m).get("data", [])) for _, m in trades if m != "pong"))[:5],
    )
    lat.sort()
    print("latency ms p50", lat[len(lat) // 2] if lat else None)
    print("public msgs", len(books))
    prev = None
    actions = {}
    chain_bad = 0
    cks = set()
    sizes = []
    for t, m in books:
        if m == "pong":
            continue
        j = json.loads(m)
        if "event" in j:
            print("evt", m[:200])
            continue
        ch = j["arg"]["channel"]
        if ch == "trades":
            if not hasattr(main, "p"):
                main.p = 1
                print("trades sample", m[:400])
            continue
        a = j.get("action")
        actions[a] = actions.get(a, 0) + 1
        d = j["data"][0]
        cks.add(d.get("checksum"))
        sizes.append(len(d["asks"]) + len(d["bids"]))
        if a == "snapshot":
            print(
                "snapshot keys",
                list(d.keys()),
                "asks",
                len(d["asks"]),
                d["asks"][0],
                "prev",
                d["prevSeqId"],
                "seq",
                d["seqId"],
            )
        elif prev is not None and d["prevSeqId"] != prev:
            chain_bad += 1
        prev = d["seqId"]
    print(
        "actions",
        actions,
        "chain_bad",
        chain_bad,
        "checksums seen",
        list(cks)[:5],
        "avg levels/msg",
        sum(sizes) / max(1, len(sizes)),
    )


asyncio.run(main())
