"""Seed two separate mixer inputs, curated training gestures and an untouched blind set."""
from random import Random


def _rows(rng,count,prefix):
    rows=[]
    for i in range(count):
        travel,ms,holds,approach=rng.uniform(.03,.96),rng.randint(120,1450),rng.randrange(0,5),rng.uniform(-1,1)
        gain=-5+16*travel+1.6*approach+.2*holds+rng.uniform(-.2,.2)
        delay=30+.23*ms+30*holds+15*travel+rng.uniform(-4,4)
        rows.append((f"{prefix}-{i:03}",travel,ms,holds,approach,gain,delay))
    return rows


def seed(conn):
    conn.execute("INSERT INTO broadcasts VALUES ('QUAY-LIVE','石埠广播冬场彩排') ON CONFLICT DO NOTHING")
    conn.execute("INSERT INTO mixer_inputs VALUES ('QUAY-LIVE','CH-01','SOCKET-Q1',6,350),"
                 "('QUAY-LIVE','CH-02','SOCKET-Q2',2,220) ON CONFLICT DO NOTHING")
    training=_rows(Random(4921),48,"EXPERT")
    blind=_rows(Random(7315),30,"BLIND")
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO known_gestures VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",training)
        cursor.executemany("INSERT INTO blind_gestures VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",blind)
