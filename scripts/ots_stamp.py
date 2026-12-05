"""Create an OpenTimestamps proof (<file>.ots) for a file, using the library directly.

The official `ots stamp` crashes on this Windows box, so this script stands in for it. It hashes
the file, adds a random nonce, and submits the digest to the public calendars. The proof starts
out pending; upgrade it later with scripts/ots_upgrade.py.

    py -I scripts/ots_stamp.py analysis/prediction-2026-12-05-book-deal.sealed.md
"""
import os
import sys
from opentimestamps.core.timestamp import DetachedTimestampFile
from opentimestamps.core.op import OpSHA256, OpAppend
from opentimestamps.core.serialize import StreamSerializationContext
from opentimestamps.calendar import RemoteCalendar

CALENDARS = [
    'https://a.pool.opentimestamps.org',
    'https://b.pool.opentimestamps.org',
    'https://a.pool.eternitywall.com',
    'https://ots.btc.catallaxy.com',
]

path = sys.argv[1]
with open(path, 'rb') as f:
    dtf = DetachedTimestampFile.from_fd(OpSHA256(), f)
print('sha256', dtf.file_digest.hex())

# nonce, then hash, as the official client does
nonced = dtf.timestamp.ops.add(OpAppend(os.urandom(16)))
leaf = nonced.ops.add(OpSHA256())

ok = 0
for url in CALENDARS:
    try:
        leaf.merge(RemoteCalendar(url).submit(leaf.msg, timeout=15))
        ok += 1
        print('submitted:', url)
    except Exception as e:
        print('failed:', url, '-', type(e).__name__, e)
if not ok:
    sys.exit('no calendar accepted the digest; nothing written')

with open(path + '.ots', 'wb') as out:
    dtf.serialize(StreamSerializationContext(out))
print('saved', path + '.ots', f'({ok} calendars)')
