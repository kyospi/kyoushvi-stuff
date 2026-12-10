# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Which bones are hair and which are clothes, also when a game names them in pinyin (19 Nov 2026).

Spring, sway and the hair collision (sway_spring.py) work on the rig's Hair and Clothes bone collections. The NTE
setup filed a bone there only when its name held "hair" (or a few English cloth words), but NTE characters name
their strands in pinyin: Elyms' bangs are Bn_liuhai_* (刘海), her side and back hair Bn_binfa_* (鬓发),
Bn_suifa_* (碎发), Bn_houfa_* (后发), Bn_dingfa_* (顶发); bows and knots Bn_hudiejie_* (蝴蝶结), Bn_huajie_* (花结),
Bn_jie_* (结); Mint's ribbons Bn_*_piaodai_* (飘带); Nanally has Bn_m_hariB* (a typo for hair in the game files).
Those stayed in "Other", so the hair never moved (Kyoushvi: "physics dan collision dari rambutnya tidak bekerja").
- kind_of(name): "HAIR", "CLOTHES" or None, from these names (no bpy). The NTE setup asks it too.
- file_unfiled(rig): for a rig set up before: such bones that sit only in "Other" (or in no collection) move to
  Hair / Clothes. sway_spring calls it before it makes a spring or a sway, so an old file needs no new setup.
Rigid parts stay out on purpose: arm armour (bijia), zippers (lalian), badges (gongpai), leg ornaments (tuishi).

R8 (Kyoushvi, 27 Nov 2026, Laevatain PMX sitting on a car's wing: "perbaiki physics, collision, dan skirt"): MMD models
name their physics bones in Japanese. Laevatain's skirt is 128 bones スカート_<row>_<column> (16 chains of 8 around the
hips) and her coat's flaps are Endfield's own spring bones (spring_base__*_jnt, spring__jnt): all of them sat in
"Other", so Make Spring, Collide with Body and Skirt Follows Legs never touched the skirt and her thighs cut through it.
Now also: スカート / ｽｶｰﾄ / skirt / 裙 (skirt), リボン / ribbon, ネクタイ (tie), マント (cloak) and Endfield's spring_*
bones are clothes; 髪 / 髮 (and the Chinese hair words) are hair. Ornaments (飾, 饰: a hair clip) stay rigid.
"""
from setup_wizard.kyoushvi import character_profile

# a pinyin stem at the start of a name part ("Bn_liuhai_l_E01", "Bn_m_hariBa01"); case is ignored
_HAIR = character_profile.HAIR_BONE
_CLOTHES = character_profile.CLOTHES_BONE
_ORNAMENT = character_profile.ORNAMENT_BONE
_RIGIFY = character_profile.RIGIFY_PREFIXES
_FILED = {"HAIR": "Hair", "CLOTHES": "Clothes"}


def kind_of(name):
    """"HAIR", "CLOTHES" or None for a bone name."""
    if name.startswith(_RIGIFY) or _ORNAMENT.search(name):
        return None
    if _HAIR.search(name) or "hair" in name.lower():
        return "HAIR"
    if _CLOTHES.search(name):
        return "CLOTHES"
    return None


def file_unfiled(rig):
    """Move hair / clothes bones that sit only in "Other" (or in no collection) to Hair / Clothes.
    Returns {"HAIR": count, "CLOTHES": count}. A bone the user put in another collection is left alone."""
    moved = dict.fromkeys(_FILED, 0)
    data = rig.data if rig is not None else None
    if data is None or not hasattr(data, "collections"):
        return moved
    for bone in data.bones:
        kind = kind_of(bone.name)
        if kind is None:
            continue
        where = {collection.name for collection in bone.collections}
        if not where <= {"Other"}:
            continue
        target = data.collections.get(_FILED[kind]) or data.collections.new(_FILED[kind])
        for collection in list(bone.collections):
            collection.unassign(bone)
        target.assign(bone)
        moved[kind] += 1
    return moved
