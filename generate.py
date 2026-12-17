#!/usr/bin/env python3
"""Generate the lab dataset: a customer dimension, an initial orders table, and
daily CDC change batches in two flavours (updates spread across all history vs
concentrated in the last 30 days).

    python generate.py                    # 5M orders, quick
    python generate.py --scale 50000000   # realistic partition counts

Output is gzipped CSV under data/. Every order's attributes are derived from a
hash of its order_id, so the dataset is reproducible for a given --seed and a
change batch can reconstruct any historical row without holding it in memory.
"""

import argparse
import gzip
import os
import sys
import time
from array import array
from datetime import datetime, timedelta, timezone

MASK64 = (1 << 64) - 1

STATUS = ["NEW", "PAID", "SHIPPED", "DELIVERED", "CANCELLED"]
REGIONS = ["us-east", "us-west", "eu-west", "eu-north", "apac-south", "apac-east"]
CHANNELS = ["web", "mobile", "partner", "phone", "kiosk"]
SEGMENTS = ["enterprise", "midmarket", "smb", "consumer"]
COUNTRIES = ["US", "GB", "DE", "IN", "AU", "JP", "BR", "CA", "FR", "SG"]
WORDS = [
    "expedited", "gift", "fragile", "backorder", "bulk", "reorder", "promo",
    "replacement", "warranty", "pickup", "subscription", "trial", "bundle",
]

HISTORY_DAYS = 730
LATE_DAYS = 30
BATCH_DAYS = 7
LATE_FRACTION = 0.02
CANCEL_CHANCE = 0.07
UPDATE_FRACTION = 0.70
ROWS_PER_FILE = 2_000_000

ORDER_HEADER = "order_id,customer_id,order_ts,status,amount,region,channel,notes"
CHANGE_HEADER = "change_op,change_ts," + ORDER_HEADER
CUSTOMER_HEADER = "customer_id,customer_name,country,segment,signup_date"


def mix(x):
    """splitmix64. Cheap deterministic hash so any row is reconstructable."""
    x = (x + 0x9E3779B97F4A7C15) & MASK64
    x ^= x >> 30
    x = (x * 0xBF58476D1CE4E5B9) & MASK64
    x ^= x >> 27
    x = (x * 0x94D049BB133111EB) & MASK64
    x ^= x >> 31
    return x


def build_customer_pool(n_customers, pool_size, zipf_s=1.1):
    """Sampling pool whose composition is Zipf-skewed, so a handful of customers
    dominate the orders table. Every customer appears at least once."""
    weights = [1.0 / ((i + 1) ** zipf_s) for i in range(n_customers)]
    total = sum(weights)
    remaining = max(0, pool_size - n_customers)
    pool = array("i", range(1, n_customers + 1))
    for i, w in enumerate(weights):
        k = int(w / total * remaining)
        if k:
            pool.extend(array("i", [i + 1]) * k)
    return pool


def day_table(first_day, last_day):
    """Precomputed YYYY-MM-DD per epoch-day index. Avoids a strftime per row."""
    base = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return {d: (base + timedelta(days=d)).strftime("%Y-%m-%d")
            for d in range(first_day, last_day + 1)}


def fmt_ts(epoch, days):
    return "%s %02d:%02d:%02d" % (
        days[epoch // 86400],
        (epoch % 86400) // 3600,
        (epoch % 3600) // 60,
        epoch % 60,
    )


class Orders:
    """Derives an order's attributes from its id. Pure function of (seed, id)."""

    def __init__(self, seed, pool, start_epoch, step):
        self.seed = seed
        self.pool = pool
        self.pool_len = len(pool)
        self.start_epoch = start_epoch
        self.step = step

    def customer_id(self, order_id):
        return self.pool[mix(order_id ^ self.seed) % self.pool_len]

    def order_ts(self, order_id):
        """Initial orders sit in near-arrival order: a monotonic base plus a few
        minutes of jitter. This is what makes the table naturally clustered."""
        h = mix(order_id ^ (self.seed + 11))
        jitter = (h % 600) - 300
        return self.start_epoch + int((order_id - 1) * self.step) + jitter

    def attrs(self, order_id):
        h = mix(order_id ^ (self.seed + 23))
        amount = 5.0 + (h % 400_000) / 100.0
        region = REGIONS[(h >> 20) % len(REGIONS)]
        channel = CHANNELS[(h >> 26) % len(CHANNELS)]
        w1 = WORDS[(h >> 32) % len(WORDS)]
        w2 = WORDS[(h >> 38) % len(WORDS)]
        return amount, region, channel, "%s %s" % (w1, w2)

    def row(self, order_id, status, ts_epoch, days, amount=None):
        derived, region, channel, notes = self.attrs(order_id)
        return "%d,%d,%s,%s,%.2f,%s,%s,%s" % (
            order_id, self.customer_id(order_id), fmt_ts(ts_epoch, days),
            status, derived if amount is None else amount,
            region, channel, notes,
        )


def initial_status(order_id, position_fraction):
    """Older orders are mostly settled; recent ones are still in flight."""
    h = mix(order_id ^ 0xA5A5) % 100
    if h < CANCEL_CHANCE * 100:
        return 4
    if position_fraction > 0.995:
        return 0
    if position_fraction > 0.98:
        return 1 if h % 2 else 2
    if position_fraction > 0.94:
        return 2 if h % 3 else 3
    return 3


def write_lines(path, header, lines):
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as fh:
        fh.write(header)
        fh.write("\n")
        fh.write("\n".join(lines))
        fh.write("\n")


def gen_customers(path, n_customers, seed):
    base = datetime(2019, 1, 1)
    lines = []
    for cid in range(1, n_customers + 1):
        h = mix(cid ^ (seed + 7))
        signup = (base + timedelta(days=(h % 2200))).strftime("%Y-%m-%d")
        lines.append("%d,customer_%06d,%s,%s,%s" % (
            cid, cid, COUNTRIES[(h >> 12) % len(COUNTRIES)],
            SEGMENTS[(h >> 18) % len(SEGMENTS)], signup,
        ))
    write_lines(path, CUSTOMER_HEADER, lines)


def gen_initial(outdir, orders, n_orders, status_state, days):
    paths = []
    for start in range(0, n_orders, ROWS_PER_FILE):
        end = min(start + ROWS_PER_FILE, n_orders)
        lines = []
        for order_id in range(start + 1, end + 1):
            s = initial_status(order_id, order_id / n_orders)
            status_state[order_id - 1] = s
            lines.append(orders.row(order_id, STATUS[s],
                                    orders.order_ts(order_id), days))
        path = os.path.join(outdir, "orders_%05d.csv.gz" % (start // ROWS_PER_FILE))
        write_lines(path, ORDER_HEADER, lines)
        paths.append(path)
        print("  %s  %d rows" % (os.path.basename(path), end - start))
    return paths


def advance(status_state, order_id, orders):
    """Move an order one step along its lifecycle. A settled order instead gets a
    billing correction, which is what a real CDC feed does to closed records --
    and it keeps updates landing across the whole table, not just the tail."""
    cur = status_state[order_id - 1]
    if cur >= 3:
        amount = orders.attrs(order_id)[0]
        delta = (mix(order_id ^ 0x5EED) % 2000) / 100.0 - 10.0
        return STATUS[cur], max(0.01, round(amount + delta, 2))
    nxt = 4 if (cur <= 1 and mix(order_id) % 100 < CANCEL_CHANCE * 100) else cur + 1
    status_state[order_id - 1] = nxt
    return STATUS[nxt], None


def gen_changes(outdir, orders, n_orders, status_state, days, spread, batch_rows,
                now_epoch, seed):
    """One file per day. 70% status updates to existing orders, 30% new orders,
    a slice of which arrive late. `spread` decides whether the updates touch all
    of history or only the last 30 days -- that is the write-amplification lever."""
    os.makedirs(outdir, exist_ok=True)
    next_id = n_orders + 1
    recent_window = int(LATE_DAYS * 86400 / orders.step) if orders.step else n_orders
    for day in range(1, BATCH_DAYS + 1):
        change_epoch = now_epoch + day * 86400
        lines = []
        n_updates = int(batch_rows * UPDATE_FRACTION)
        made = 0
        while made < n_updates:
            h = mix((day << 40) ^ made ^ (seed + 101))
            if spread == "recent":
                lo = max(1, n_orders - recent_window)
                order_id = lo + h % max(1, n_orders - lo + 1)
            else:
                order_id = 1 + h % n_orders
            status, amount = advance(status_state, order_id, orders)
            ts = change_epoch - (h >> 20) % 86400
            lines.append("U,%s,%s" % (
                fmt_ts(ts, days),
                orders.row(order_id, status, orders.order_ts(order_id), days,
                           amount),
            ))
            made += 1

        for k in range(batch_rows - made):
            h = mix((day << 44) ^ k ^ (seed + 211))
            late = (h % 1000) < LATE_FRACTION * 1000
            ts = change_epoch - ((h >> 16) % (LATE_DAYS * 86400) if late
                                 else (h >> 16) % 86400)
            lines.append("I,%s,%s" % (
                fmt_ts(change_epoch, days),
                orders.row(next_id, STATUS[0], ts, days),
            ))
            next_id += 1

        path = os.path.join(outdir, "changes_day_%02d.csv.gz" % day)
        write_lines(path, CHANGE_HEADER, lines)
        print("  %s  %d rows (%d updates, %d inserts)" % (
            os.path.basename(path), len(lines), made, len(lines) - made))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scale", type=int, default=5_000_000,
                    help="initial order count (default 5,000,000)")
    ap.add_argument("--customers", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=20261122)
    ap.add_argument("--outdir", default="data")
    args = ap.parse_args()

    if args.scale < 1000 or args.customers < 100:
        sys.exit("scale and customers need to be meaningfully large")

    t0 = time.time()
    os.makedirs(args.outdir, exist_ok=True)
    orders_dir = os.path.join(args.outdir, "orders")
    os.makedirs(orders_dir, exist_ok=True)

    now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    now_epoch = int(now.timestamp())
    start_epoch = now_epoch - HISTORY_DAYS * 86400
    days = day_table((start_epoch - LATE_DAYS * 86400) // 86400,
                     (now_epoch + (BATCH_DAYS + 2) * 86400) // 86400)

    print("building customer pool (%d customers)" % args.customers)
    pool = build_customer_pool(args.customers, max(2_000_000, args.customers * 10))
    top20 = sum(1 for c in pool if c <= 20) / len(pool)
    print("  top 20 customers hold %.1f%% of orders" % (top20 * 100))

    step = HISTORY_DAYS * 86400 / args.scale
    orders = Orders(args.seed, pool, start_epoch, step)
    status_state = array("b", bytes(args.scale))

    print("customers -> %s" % args.outdir)
    gen_customers(os.path.join(args.outdir, "customers.csv.gz"),
                  args.customers, args.seed)

    print("initial orders (%d) -> %s" % (args.scale, orders_dir))
    gen_initial(orders_dir, orders, args.scale, status_state, days)

    batch_rows = max(1000, args.scale // 100)
    for spread in ("uniform", "recent"):
        print("change batches, updates spread=%s" % spread)
        state = array("b", status_state)
        gen_changes(os.path.join(args.outdir, "changes", spread), orders,
                    args.scale, state, days, spread, batch_rows, now_epoch,
                    args.seed)

    print("done in %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
