"""Generate CYCLOPS.MX2 - "Cyclops Ring", an XL (144x144) 4-player map for
Heroes of Might and Magic II: The Price of Loyalty.

One big round island (about 80% of the map). Four heroes start on boats in the
sea corners. The Cyclops castle in the centre sits inside a ring of mountains
with two barrier gates (green and red); the passwords are kept in two
traveller's tents hidden on the island.

usage: python3 build_cyclops.py [output.mx2] [objects.md]
"""
import math
import random
import struct
import sys
from collections import deque

import build_map as bm
from build_map import (M, KNIGHT, BARBARIAN, SORCERESS, WARLOCK, WIZARD, NECRO, BLUE, GREEN, RED, YELLOW, NEUTRAL,
                       MONSTER0, HERO0, RES, CHEST, ART_TREASURE, ART_MINOR, ART_MAJOR, ORE, SULFUR, CRYSTAL, GEMS,
                       GOLD, town_type, town_record, hero_record, smooth, blocked_cells)
from editor import CAT, MO, ACTION, G2T
from terrain import WATER, GRASS, SNOW, SWAMP, LAVA, DESERT, DIRT, WASTELAND

N = 144
C = 72
SEED = 20261213
rng = random.Random(SEED)
bm.rng = rng  # Builder.place uses the module rng

# ---------------------------------------------------------------- catalogue
MINE_BASE = {GRASS: 30, SNOW: 41, SWAMP: 52, LAVA: 63, DESERT: 74, DIRT: 87, WASTELAND: 19}
SAWMILL = {GRASS: 789, SNOW: 556, SWAMP: 789, LAVA: 618, DESERT: 661, DIRT: 774, WASTELAND: 743}
SIGN = {GRASS: 776, SNOW: 551, SWAMP: 573, LAVA: 617, DESERT: 659, DIRT: 776, WASTELAND: 776}
ALCH_LAB = {SNOW: 552}
ALCH_LAB_ANY = 770
BOAT = 461
MAP_EVENT = 783
BARRIER = {"green": 813, "red": 816}   # catalogue index; colour = id - OVERLAY_BARRIERS
TENT = {"green": 821, "red": 824}
BARRIER_COLOUR = {"green": 4, "red": 7}
GENERIC_MOUNTAINS = [0, 1, 2, 3, 4, 5]
DIRT_MOUNTAINS = [79, 80, 81, 82, 83, 84, 85, 86]
DIRT_ROCKS = [685, 689, 690]  # one-tile fillers

# ---------------------------------------------------------------- geometry
R_ISLAND, P_ISLAND = 69.0, 2.7      # superellipse: round, but fills ~80% of the map
RING_IN, RING_OUT = 9.5, 13.0       # mountain ring around the Cyclops castle
# gates: two-tile corridors through the south of the ring, approached from the south
GATES = {"green": C - 6, "red": C + 7}   # barrier x (its sprite also casts a shadow on x - 1)


def ring_d(x, y):
    return math.hypot(x - C, y - C)


# sector grounds (clockwise from east); y grows downwards
SECTORS = [  # (centre angle in degrees, ground)
    (0, SWAMP),        # E  - Sorceress and Knight towns, red tent
    (45, DIRT),        # SE - Baron Utko (Knight)
    (90, WASTELAND),   # S
    (135, DESERT),     # SW - Pirat Kaban (Wizard)
    (180, WASTELAND),  # W  - Warlock and Wizard towns, green tent
    (-135, LAVA),      # NW - Lord Oj (Warlock)
    (-90, SNOW),       # N
    (-45, GRASS),      # NE - Snusmumrik (Sorceress)
]

PLAYERS = [  # corner, colour, faction, ground, hero name, army, nearby town
    dict(corner=(0, 0), color=RED, faction=WARLOCK, name="Lord Oj", town="Ashgate",
         army=[(M["hydra"], 5), (M["minotaur"], 5), (M["centaur"], 5), (M["gargoyle"], 5), (M["griffin"], 5)],
         garrison=[(M["centaur"], 10), (M["gargoyle"], 4)], rare=SULFUR),
    dict(corner=(143, 0), color=GREEN, faction=SORCERESS, name="Snusmumrik", town="Mossbrook",
         army=[(M["sprite"], 5), (M["dwarf"], 5), (M["unicorn"], 5), (M["druid"], 5), (M["elf"], 5)],
         garrison=[(M["sprite"], 12), (M["dwarf"], 4)], rare="mercury"),
    dict(corner=(143, 143), color=BLUE, faction=KNIGHT, name="Baron Utko", town="Utkoburg",
         army=[(M["archer"], 5), (M["pikeman"], 5), (M["peasant"], 5), (M["swordsman"], 5), (M["cavalry"], 5)],
         garrison=[(M["peasant"], 25), (M["archer"], 5)], rare=CRYSTAL),
    dict(corner=(0, 143), color=YELLOW, faction=WIZARD, name="Pirat Kaban", town="Saltmarsh",
         army=[(M["boar"], 5), (M["halfling"], 5), (44, 5), (M["iron_golem"], 5), (M["roc"], 5)],  # 44 = archmage
         garrison=[(M["halfling"], 12), (M["boar"], 4)], rare=GEMS),
]

# guards by strength
WEAK = [("goblin", 18), ("wolf", 6), ("orc", 10), ("peasant", 30), ("halfling", 14), ("sprite", 14), ("skeleton", 16),
        ("zombie", 10), ("rogue", 10), ("centaur", 8)]
MEDIUM = [("ogre", 12), ("troll", 8), ("griffin", 10), ("minotaur", 8), ("nomad", 14), ("swordsman", 16),
          ("unicorn", 6), ("iron_golem", 12), ("vampire", 8), ("mummy", 14), ("medusa", 10), ("elf", 16)]
STRONG = [("cyclops", 10), ("hydra", 8), ("giant", 8), ("genie", 8), ("lich", 10), ("paladin", 10),
          ("phoenix", 5), ("earth_el", 16), ("fire_el", 16), ("water_el", 16)]
ELITE = [("black_dragon", 6), ("titan", 6), ("bone_dragon", 10), ("red_dragon", 8), ("green_dragon", 10)]
M.setdefault("paladin", 9)
M.setdefault("earth_el", 62)
M.setdefault("fire_el", 64)
M.setdefault("water_el", 65)


def superellipse(x, y, wobble):
    dx, dy = (x - C + 0.5) / R_ISLAND, (y - C + 0.5) / R_ISLAND
    a = math.atan2(dy, dx)
    r = 1 + wobble(a)
    return (abs(dx) ** P_ISLAND + abs(dy) ** P_ISLAND) ** (1 / P_ISLAND) <= r


def make_wobble(seed, amp):
    g = random.Random(seed)
    waves = [(g.randint(3, 9), g.uniform(0, 2 * math.pi), g.uniform(0.3, 1.0)) for _ in range(5)]
    norm = sum(w[2] for w in waves)
    return lambda a: amp * sum(w * math.sin(f * a + p) for f, p, w in waves) / norm


def sector_ground(x, y):
    dx, dy = x - C, y - C
    a = math.degrees(math.atan2(dy, dx))
    r = math.hypot(dx, dy)
    a += 9 * math.sin(r / 7.0) + 5 * math.sin(r / 3.1 + 1.3)  # wavy borders
    best = min(SECTORS, key=lambda s: abs((a - s[0] + 180) % 360 - 180))
    return best[1]


ISLETS = {}


def build_ground():
    wob = make_wobble(SEED, 0.035)
    g = [WATER] * (N * N)
    for y in range(1, N - 1):
        for x in range(1, N - 1):
            if not superellipse(x, y, wob):
                continue
            d = ring_d(x, y)
            g[y * N + x] = DIRT if d <= 17 else sector_ground(x, y)
    # starting islets in the sea corners (3x3), one per player
    for p in PLAYERS:
        cx, cy = p["corner"]
        sx, sy = (1 if cx == 0 else -1), (1 if cy == 0 else -1)
        ground = sector_ground(C + sx * -40, C + sy * -40)
        tiles = [(cx + sx * (5 + i), cy + sy * (5 + j)) for i in range(3) for j in range(3)]
        for x, y in tiles:
            g[y * N + x] = ground
        ISLETS[p["name"]] = tiles
    return g


bm.build_ground = build_ground  # Builder() reads the ground from the module


# ---------------------------------------------------------------- helpers
def corner_local(p, dx, dy):
    cx, cy = p["corner"]
    return cx + (dx if cx == 0 else -dx), cy + (dy if cy == 0 else -dy)


def mine_type(b, kind, x, y):
    gr = b.ground(x, y)
    if kind == "mercury":
        return ALCH_LAB.get(gr, ALCH_LAB_ANY)
    if kind == "wood":
        return SAWMILL.get(gr, 774)
    return MINE_BASE.get(gr, 6) + kind


def pick_guard(tier):
    name, cnt = rng.choice(tier)
    return M[name], cnt + rng.randint(-cnt // 5, cnt // 5)


class Content:
    def __init__(self, b):
        self.b = b
        self.m = b.m
        self.tally = {"mines": 0, "piles": 0, "guards": 0, "chests": 0, "artifacts": 0}

    def guarded(self, ti, x, y, tier, label, search=5, reserve_front=True, guard=None):
        _, p = self.b.place(ti, x, y, search=search, reserve_front=reserve_front, label=label)
        mt, cnt = guard or pick_guard(tier)
        self.b.guard_front(p, mt, cnt, dx=rng.choice((1, -1)))
        self.tally["guards"] += 1
        return p

    def mine(self, kind, x, y, tier, guard=None):
        self.tally["mines"] += 1
        return self.guarded(mine_type(self.b, kind, x, y), x, y, tier, "mine", search=7, guard=guard)

    def pile(self, res, x, y, tier):
        self.tally["piles"] += 1
        return self.guarded(RES[res], x, y, tier, res, search=4)

    def chest(self, x, y, tier):
        self.tally["chests"] += 1
        return self.guarded(CHEST, x, y, tier, "chest", search=4)

    def artifact(self, kind, x, y, tier, guard=None):
        self.tally["artifacts"] += 1
        return self.guarded(kind, x, y, tier, "artifact", search=4, guard=guard)

    def tent(self, colour, x, y, guard):
        p = self.guarded(TENT[colour], x, y, None, f"{colour} traveller's tent", search=4, guard=guard)
        self.m.cell(*p).meta = BARRIER_COLOUR[colour]
        return p

    def town(self, owner, faction, x, y, name, army, castle=False, search=5):
        cell, p = self.b.place(town_type(owner, faction, castle), x, y, search=search, label=f"town {name}")
        self.m.add_extra_record(cell, town_record(owner, faction, castle, name, army=army))
        # the entrance tile: this is where the town list (and the victory condition) points
        i = next(i for i, c in enumerate(self.m.cells) if c is cell)
        return i % N, i // N

    def sign(self, x, y, text, search=4):
        cell, p = self.b.place(SIGN.get(self.b.ground(x, y), 776), x, y, search=search, label="sign")
        self.m.add_sign(cell, text)
        return p

    def hidden_event(self, x, y, text, search=3):
        cell, p = self.b.place(MAP_EVENT, x, y, search=search, reserve_front=False, label="hidden event")
        self.m.add_map_event(cell, p[0], p[1], text, colors=(BLUE, GREEN, RED, YELLOW), cancel_after_visit=False)
        return p


# ---------------------------------------------------------------- texts
GREEN_CLUE = ("Scratched on the stone: 'The GREEN word is kept by a hermit. His tent stands on the far WEST shore, "
              "in the grey wastelands, where the land ends and the sea begins. Dragons of his colour sleep at his door.'")
RED_CLUE = ("Scratched on the stone: 'The RED word is kept by a hermit. Her tent stands on the far EAST shore, "
            "among the swamps, where the reeds meet the sea. Dragons of her colour sleep at her door.'")
GATE_CLUE = ("The Cyclops King hides behind a ring of mountains. Two gates lead in, both from the south: "
             "the GREEN gate and the RED gate. Neither opens without its password.")
STORY = ("The Cyclops King has taken the heart of the great island and walled it with mountains. "
         "You arrive by sea with a small band of loyal troops and no town to call your own. "
         "Sail to the shore and take the town nearby within 7 days, or your people will abandon you. "
         "Then raise its walls into a castle, gather your strength and storm the Cyclops castle in the centre.")
RUMOURS = [
    "They say two hermits know the passwords to the Cyclops gates: one lives on the western shore, one on the eastern.",
    "A drunk sailor swears the green gate is held by a hundred bone dragons, and the red gate by a thousand skeletons.",
    "The Cyclops King keeps a hundred of each: cyclopes, ogres, trolls, wolves and goblins. Nobody passes without a fight.",
]
HIDDEN = [
    "A dying scout whispers: 'Green... the west shore... a tent among the wastes...'",
    "A dying scout whispers: 'Red... the east shore... a tent in the swamp...'",
    "You find an old map. The ring of mountains has only two openings, both on the southern side.",
    "Carved into a tree: 'Without the word, the barrier will not move. Find the hermits first.'",
]


# ---------------------------------------------------------------- the map
def build():
    b = bm.Builder()
    m = b.m
    k = Content(b)
    summary = {}

    # ---------- mountain ring and the Cyclops castle (placed first: they need exact tiles)
    corridor = set()
    for colour, gx in GATES.items():
        for x in (gx,):  # the barrier's left tile is only its shadow, so the corridor is one tile wide
            for y in range(C, N):
                d = ring_d(x, y)
                if RING_IN - 1 <= d <= RING_OUT + 0.5:
                    corridor.add((x, y))
    band = {(x, y) for y in range(N) for x in range(N)
            if RING_IN <= ring_d(x, y) <= RING_OUT and (x, y) not in corridor}
    gates = {}
    for colour, gx in GATES.items():
        ys = sorted(y for (x, y) in corridor if x == gx and RING_IN <= ring_d(x, y) <= RING_OUT)
        by = ys[len(ys) // 2]
        cell = m.place(BARRIER[colour], gx, by)
        b.placed_objects.append((f"{colour} barrier", gx, by, BARRIER[colour], cell))
        cell.meta = BARRIER_COLOUR[colour]
        b.reserved.add((gx, by))
        # guard right in front of the barrier: nobody reaches it without a fight
        out_y = by + 1
        b.reserved.discard((gx, out_y))
        if colour == "green":
            gpos = b.monster(M["bone_dragon"], 100, gx, out_y, search=0, label="green gate guard")
        else:
            gpos = b.monster(M["skeleton"], 1000, gx, out_y, search=0, label="red gate guard")
        gates[colour] = dict(barrier=(gx, by), guard=gpos)
    b.reserved.update(corridor)
    fill_ring(b, band)
    summary["gates"] = gates
    boss = k.town(NEUTRAL, BARBARIAN, C + 2, C + 2, "Cyclopolis",
                  [(M["cyclops"], 100), (M["ogre"], 100), (M["troll"], 100), (M["wolf"], 100), (M["goblin"], 100)],
                  castle=True, search=2)
    summary["boss"] = boss
    k.artifact(ART_MAJOR, C - 5, C - 3, None, guard=(M["cyclops"], 30))

    # ---------- players: islet + boat + hero; nearby neutral town with castle materials
    for p in PLAYERS:
        col, fac = p["color"], p["faction"]
        tiles = ISLETS[p["name"]]
        hx, hy = corner_local(p, 6, 6)
        hcell, hpos = b.place(HERO0 + col * 7 + fac, hx, hy, search=0, reserve_front=False, label="hero")
        m.add_extra_record(hcell, hero_record(col, army=p["army"], name=p["name"]))
        bx, by = corner_local(p, 8, 8)
        m.place(BOAT, bx, by)
        b.reserved.update(set(tiles) | {(bx, by)})
        s = dict(hero=hpos, boat=(bx, by))
        L = lambda dx, dy: corner_local(p, dx, dy)
        s["town"] = k.town(NEUTRAL, fac, *L(27, 27), p["town"], p["garrison"])
        k.sign(*L(23, 21), GATE_CLUE if col in (RED, BLUE) else (GREEN_CLUE if col == YELLOW else RED_CLUE))
        # castle materials: wood and ore piles, gold, sawmill and ore mine; weak guards
        for dx, dy in ((22, 31), (31, 22), (34, 30)):
            k.pile("wood", *L(dx, dy), WEAK)
        for dx, dy in ((30, 34), (25, 35), (36, 25)):
            k.pile("ore", *L(dx, dy), WEAK)
        for dx, dy in ((33, 37), (38, 33)):
            k.pile("gold", *L(dx, dy), WEAK)
        k.mine("wood", *L(41, 21), WEAK)
        k.mine(ORE, *L(21, 41), WEAK)
        k.chest(*L(40, 41), WEAK)
        # further out: gold, the faction's rare resource, treasure
        k.mine(GOLD, *L(48, 34), MEDIUM)
        k.mine(p["rare"], *L(34, 48), MEDIUM)
        k.artifact(ART_TREASURE, *L(45, 45), MEDIUM)
        k.pile("gems" if fac in (WIZARD, SORCERESS) else "sulfur", *L(50, 26), MEDIUM)
        k.pile("mercury" if fac in (WIZARD, SORCERESS) else "crystal", *L(26, 50), MEDIUM)
        summary[p["name"]] = s

    # ---------- west and east: two neutral towns each, plus the hermits' tents
    side = [
        (WARLOCK, 14, 50, "Blackspire", [(M["centaur"], 30), (M["gargoyle"], 15), (M["griffin"], 8), (M["minotaur"], 4)]),
        (WIZARD, 14, 98, "Starfall", [(M["halfling"], 30), (M["boar"], 15), (M["iron_golem"], 10), (M["roc"], 4)]),
        (SORCERESS, 131, 50, "Elderwood", [(M["sprite"], 30), (M["dwarf"], 15), (M["elf"], 12), (M["druid"], 5)]),
        (KNIGHT, 131, 98, "Highmoor", [(M["peasant"], 50), (M["archer"], 15), (M["pikeman"], 12), (M["swordsman"], 6)]),
    ]
    for fac, x, y, name, army in side:
        summary[name] = k.town(NEUTRAL, fac, x, y, name, army, search=6)
    # green tent: far west shore; red tent: far east shore
    gt = k.tent("green", 6, 74, (M["green_dragon"], 15))
    rt = k.tent("red", 138, 74, (M["red_dragon"], 15))
    summary["green tent"], summary["red tent"] = gt, rt
    for x in (20, 123):
        k.mine(CRYSTAL if x < C else SULFUR, x, 62, MEDIUM)
        k.mine(GEMS if x < C else "mercury", x, 86, MEDIUM)
        k.mine(GOLD, x + (6 if x < C else -6), 74, STRONG)
        k.chest(x, 70, MEDIUM)
        k.artifact(ART_MINOR, x + (8 if x < C else -8), 56, STRONG)
        k.artifact(ART_MINOR, x + (8 if x < C else -8), 92, STRONG)

    # ---------- north and south
    for y, kinds in ((14, (CRYSTAL, GEMS)), (130, (SULFUR, "mercury"))):
        k.mine(kinds[0], 58, y, MEDIUM)
        k.mine(kinds[1], 86, y, MEDIUM)
        k.mine(GOLD, 72, y + (8 if y < C else -8), STRONG)
        k.artifact(ART_MAJOR, 72, y - (4 if y < C else -4) + (0 if y < C else 0), ELITE)
        k.chest(64, y + (3 if y < C else -3), MEDIUM)
        k.chest(80, y + (3 if y < C else -3), MEDIUM)
        for x in (50, 94):
            k.pile(rng.choice(["gems", "crystal", "sulfur", "mercury"]), x, y + (6 if y < C else -6), MEDIUM)

    # ---------- the middle belt around the ring: strong guards, big rewards
    for a in range(0, 360, 45):
        ang = math.radians(a + 22.5)
        x, y = int(C + 24 * math.cos(ang)), int(C + 24 * math.sin(ang))
        k.artifact(ART_MAJOR if a % 90 == 0 else ART_MINOR, x, y, ELITE if a % 90 == 0 else STRONG)
        x, y = int(C + 31 * math.cos(math.radians(a))), int(C + 31 * math.sin(math.radians(a)))
        k.pile("gold", x, y, STRONG)
        k.chest(int(C + 20 * math.cos(math.radians(a))), int(C + 20 * math.sin(math.radians(a))), STRONG)

    # ---------- signs at the gates, hidden whispers, rumours, story
    for colour, g in gates.items():
        gx, gy = g["guard"]
        text = ("The GREEN gate. The hermit of the western shore knows its password."
                if colour == "green" else "The RED gate. The hermit of the eastern shore knows its password.")
        k.sign(gx + (-3 if colour == "green" else 3), gy + 2, text)
    for (x, y), text in zip(((44, 72), (100, 72), (72, 104), (72, 40)), HIDDEN):
        k.hidden_event(x, y, text)
    for r in RUMOURS:
        m.add_rumour(r)
    m.add_time_event(STORY, first_day=1, colors=(BLUE, GREEN, RED, YELLOW))

    bm.decorate(b)
    return b, k, summary


def fill_ring(b, band):
    """Cover every band tile with mountains, then single rocks."""
    m = b.m
    taken = set()
    cells = sorted(band)
    rng.shuffle(cells)
    blockers = {}
    for ti in GENERIC_MOUNTAINS + DIRT_MOUNTAINS + DIRT_ROCKS:
        t = CAT[ti]
        blk = [(c, r) for r in range(6) for c in range(8)
               if t["frames"][r * 8 + c] != 255 and not t["shadowRows"][r][c] and not t["overlayRows"][r][c]]
        allc = [(c, r) for r in range(6) for c in range(8) if t["frames"][r * 8 + c] != 255]
        blockers[ti] = (blk, allc)
    big = GENERIC_MOUNTAINS + DIRT_MOUNTAINS
    for tries in (big, DIRT_ROCKS):
        for x, y in cells:
            if (x, y) in taken:
                continue
            opts = tries[:]
            rng.shuffle(opts)
            opts.sort(key=lambda ti: -len(blockers[ti][0]))
            done = False
            for ti in opts:
                blk, allc = blockers[ti]
                for bc, br in blk:
                    ax, ay = x + 7 - bc, y + 5 - br
                    cov = [(ax - 7 + c, ay - 5 + r) for c, r in blk]
                    if not all(p in band and p not in taken for p in cov):
                        continue
                    every = [(ax - 7 + c, ay - 5 + r) for c, r in allc]
                    if any(p in b.reserved and p not in band for p in every):
                        continue
                    if not m.can_place(ti, ax, ay):
                        continue
                    m.place(ti, ax, ay)
                    taken.update(cov)
                    done = True
                    break
                if done:
                    break
    b.reserved.update(band)
    left = band - taken
    b.log.append(f"mountain ring: {len(taken)} tiles blocked, {len(left)} open")
    return left


# ---------------------------------------------------------------- checks
def check(b, summary):
    m = b.m
    monster_t = MO["MAP_OBJECT_MONSTER"] | ACTION
    event_t = MO["MAP_OBJECT_MAP_EVENT"] | ACTION
    barrier_t = MO["MAP_OBJECT_BARRIER"] | ACTION
    allblk = blocked_cells(m)
    monsters = {p for p in allblk if m.cell(*p).trigger == monster_t}
    events = {p for p in allblk if m.cell(*p).trigger == event_t}
    barriers = {g["barrier"] for g in summary["gates"].values()}
    blk = allblk - monsters - events
    land = lambda x, y: 0 <= x < N and 0 <= y < N and G2T[m.cell(x, y).terrain] != 0
    issues = []

    def flood(starts, extra=frozenset(), passable=frozenset()):
        seen = set(starts)
        dq = deque(starts)
        while dq:
            x, y = dq.popleft()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q in seen or not land(*q) or q in extra or (q in blk and q not in passable):
                        continue
                    seen.add(q)
                    dq.append(q)
        return seen

    # every player can land: the shore of the big island
    shore = [(x, y) for y in range(N) for x in range(N)
             if land(x, y) and (x, y) not in blk and ring_d(x, y) > 40
             and any(0 <= x + dx < N and 0 <= y + dy < N and not land(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))]
    reach = flood(shore, passable=barriers)
    for y in range(N):
        for x in range(N):
            c = m.cell(x, y)
            if land(x, y) and c.trigger & ACTION and c.trigger not in (event_t,) \
                    and not any((x + dx, y + dy) in reach for dx in (-1, 0, 1) for dy in (0, 1)):
                if (x, y) in {q for name in ISLETS for q in ISLETS[name]}:
                    continue
                issues.append(("unreachable", x, y, {v: k for k, v in MO.items()}.get(c.trigger & 0x7F)))
    inner = [(x, y) for y in range(N) for x in range(N) if ring_d(x, y) < RING_IN - 0.5 and land(x, y)]
    # 1) barriers closed: the inside must be sealed even if the gate guards are beaten
    sealed = flood(shore)
    if any(p in sealed for p in inner):
        issues.append("ring leaks with barriers closed")
    # 2) barriers open: the gate guards (and the tiles they attack) must still block the way
    zoc = {(gx + dx, gy + dy) for g in summary["gates"].values() for gx, gy in [g["guard"]]
           for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    sealed = flood([p for p in shore if p not in zoc], extra=zoc, passable=barriers)
    if any(p in sealed for p in inner):
        issues.append("ring leaks past the gate guards")
    # 3) the castle can be reached once both are passed
    if not any(p in reach for p in inner):
        issues.append("castle unreachable even through the gates")
    land_tiles = sum(1 for y in range(N) for x in range(N) if land(x, y))
    summary["land share"] = f"{100 * land_tiles / (N * N):.1f}%"
    return issues


def header(boss):
    h = bytearray(420)
    h[0:4] = b"\x5c\x00\x00\x00"
    h[4] = 1  # normal
    h[6] = h[7] = N
    for i in (BLUE, GREEN, RED, YELLOW):
        h[8 + i] = 1
        h[14 + i] = 1
        h[20 + i] = 1
    h[26] = 4
    h[27] = 1
    h[28] = 4
    h[29] = 1   # victory: capture a town ...
    h[30] = 1   # ... the computer can win this way too
    h[31] = 1   # defeating everybody also wins
    struct.pack_into("<H", h, 32, boss[0])
    h[34] = 0   # loss: lose everything
    h[37] = 1   # no extra starting hero (heroes are placed on the map)
    races = {p["color"]: p["faction"] for p in PLAYERS}
    for c in range(6):
        h[38 + c] = races.get(c, 0xFF)
    struct.pack_into("<H", h, 44, boss[1])
    name = b"Cyclops Ring"
    h[58:58 + len(name)] = name
    desc = (b"A great round island. The Cyclops King rules its heart behind a ring of mountains with two "
            b"locked gates. Land from the sea, take a town within 7 days, find the hermits who know the "
            b"passwords and capture the Cyclops castle.")
    assert len(desc) < 300
    h[118:118 + len(desc)] = desc
    return bytes(h)


def write_object_list(b, summary, k, path):
    mon = {v: kk.replace("_", " ") for kk, v in M.items()}
    mon[44] = "archmage"
    rows = []
    for lab, x, y, ti, cell in b.placed_objects:
        if MONSTER0 <= ti < MONSTER0 + 66:
            lab = f"{lab}: {cell.meta} x {mon.get(ti - MONSTER0, ti - MONSTER0)}"
        rows.append((y, x, lab))
    out = ["# Cyclops Ring: object list", "",
           "Generated by `tools/build_cyclops.py`. Coordinates are the object's anchor (bottom-right tile), "
           "x from the left, y from the top, 0-based.", "", "| Object | x | y |", "|---|---|---|"]
    out += [f"| {lab} | {x} | {y} |" for y, x, lab in sorted(rows)]
    open(path, "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "CYCLOPS.MX2"
    b, k, summary = build()
    issues = check(b, summary)
    size, towns, mines = b.m.save(out, header(summary["boss"]))
    print("written", out, size, "bytes; towns", towns, "mines", mines, "extras", len(b.m.extra_records) - 1)
    print("terrain transition fallbacks:", len(b.failed_terrain))
    print("\n".join(b.log))
    print("tally:", k.tally)
    print("issues:", issues)
    for kk, v in summary.items():
        print(kk, v)
    if len(sys.argv) > 2:
        write_object_list(b, summary, k, sys.argv[2])
