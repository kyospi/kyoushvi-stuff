# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The ledger packer as it was before Q-06, kept to write "old files" for q_06_thin_blender.py (COMMON 4: old .blend
data keeps loading). Not a test itself.

These are _pack_column and _pack_displaced of setup_wizard/kyoushvi/keyops.py at kyoushvi/main 20bb034, unchanged
except that they take the module's helpers from `keyops`: a column of 0.0 and -0.0 is saved as one value, and the
"=q" frame shortcut compares frames without their sign. old_ledger_text(owner) re-saves an owner's ledger with them,
as a file Make Spring wrote before the fix would hold it.
"""
import array


def pack_column(keyops, values, kind):
    first = values[0]
    if all(value == first for value in values):
        return first
    if kind == "b":
        return keyops._b64("B", [1 if value else 0 for value in values])
    if kind == "i":
        typecode = "b" if all(-128 <= value <= 127 for value in values) else "i"
        return keyops._b64(typecode, values)
    narrow = array.array("f", values)
    return keyops._b64("f", values) if list(narrow) == list(values) else keyops._b64("d", values)


def pack_displaced(keyops, items):
    frames = [q for q, _layer in items]
    runs = keyops.encode_runs(frames)
    packed = {"n": len(items)}
    packed["q"] = runs if keyops.decode_runs(runs) == frames else keyops._b64("d", frames)
    owners = sorted({who for _q_, (who, _record) in items})
    packed["w"] = owners
    if len(owners) > 1:
        index = {who: spot for spot, who in enumerate(owners)}
        packed["wi"] = keyops._b64("H", [index[who] for _q_, (who, _record) in items])
    rows = [record for _q_, (_who, record) in items if record is not None]
    if len(rows) != len(items):
        packed["r"] = keyops._b64("B", [0 if record is None else 1 for _q_, (_who, record) in items])
    if rows:
        if all(row[0] == q for q, (_who, row) in items if row is not None):
            columns = ["=q"]
        else:
            columns = [pack_column(keyops, [row[0] for row in rows], keyops._PACK_KINDS[0])]
        columns += [pack_column(keyops, [row[spot] for row in rows], keyops._PACK_KINDS[spot])
                    for spot in range(1, keyops.RECORD_SIZE)]
        packed["c"] = columns
    return packed


def old_ledger_text(keyops, owner):
    """Save the ledger of `owner`'s action slot again, packed the old way. Returns the number of records repacked."""
    action, slot = owner.animation_data.action, owner.animation_data.action_slot
    ledger = keyops._load(action, slot)
    count = 0
    for owners in ledger.curves.values():
        for record in owners.values():
            if record.displaced:          # reading it unpacks it, so dump() packs it again
                count += 1
    kept_column, kept_displaced = keyops._pack_column, keyops._pack_displaced
    keyops._pack_column = lambda values, kind: pack_column(keyops, values, kind)
    keyops._pack_displaced = lambda items: pack_displaced(keyops, items)
    try:
        keyops._save(action, slot, ledger)
    finally:
        keyops._pack_column, keyops._pack_displaced = kept_column, kept_displaced
    return count
