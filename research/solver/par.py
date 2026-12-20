"""How many turns does a case take? (SPOILERS: the policy below is a playing method.)

Two numbers per case and level (1, 2, 3 = private questions per turn):

  methodical  a sensible routine that sees only what a player sees: each turn it goes to the suspect whose alibi
              and questions can still tell the most (unknown facts of the murder first, then those who can still
              be the murderer, and the fingerprints where they can matter), and never asks what is already known
              while anything else is left. Stops when solver.suspects() leaves one name (the accomplice game:
              one pair, as I ACCUSE needs both).
  ideal       the fewest turns found when every choice is made knowing the answers in advance (greedy search,
              so an upper bound of the true minimum). Nobody plays like this; it is the floor.

The accusation itself is not counted.

    python par.py fair [n] [level]       random deals, as game/dealer.py makes them
    python par.py classic [n] [level]    deals of the ROM (emulator sweep)
    add 'ideal' to compute the floor too (slow)
    python par.py case <case as JSON> <level>    one case, prints the methodical number (the game window calls this)
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'game'))
from rules import CARDS, male
from solver import suspects, lie_suspects, frame_suspects
from rules import FRAMED


def partial(obs, asked, visited):
    return {'victim': obs['victim'], 'scene': obs['scene'], 'alibi': {s: obs['alibi'][s] for s in visited},
            'ans': {k: obs['ans'][k] for k in asked}}


def methodical(obs, level, cap=120, trace=None, once=False, lies=False, framed=(), sus=None, inverted=False):
    """once: a draft rule - every suspect can be visited one time only.
    lies: the game of two false alibis - a question whose answer the alibi gave already tests that alibi.
    framed: the accomplice game (rules.FRAMED) - a fact of these questions counts as known once three agree on it;
    it stops when one pair (murderer, accomplice) is left, as I ACCUSE needs both. Once the murderer is known, only
    these questions are asked: of the murderer, for the story, and of those who can still be the accomplice, first
    where the story is known to go against a fact, then of those not visited yet.
    sus: the solver to use instead (a draft rule).
    inverted: everybody lies (liar.py) - every alibi field is false, so the side named tells the side, and asking
    what the alibi named pays; weights tuned on 60 cases (VARIANTS_PLAN.md, step 3b)."""
    people = sorted(obs['alibi'])
    visited, asked = set(), set()
    cand, worlds, pairs = set(people), {}, set()
    for turn in range(1, cap + 1):
        def known(q):
            v = [obs['ans'][k] for k in asked if k[1] == q]
            if q not in framed: return v[0] if v else None
            return next((a for a in set(v) if v.count(a) >= 3), None)
        fact = {q: known(q) for q in range(1, 9)}
        heard = {q: sum(1 for k in asked if k[1] == q) for q in framed}
        sex = None if fact[2] is None else fact[2] == 'Y'
        weapon_q = None if fact[4] is None else 13 if fact[4] == 'Y' else 14
        told = lambda s, q: obs['ans'][(s, q)] if (s, q) in asked else None
        guns = (fact[5], fact[6])
        # what the possible states of affairs (one per remaining name) say about s: (place, side, area, at a gun)
        views = lambda s: {(loc[s], *amap[loc[s]], loc[s] in guns) for amap, loc in worlds.values()}
        spots = {(amap[loc[m]][0], amap[loc[m]][1], loc[m] in 'ABC') for m, (amap, loc) in worlds.items()}
        splits = lambda s, *i: len({tuple(v[k] for k in i) for v in views(s)}) > 1      # they disagree about s
        # the accomplice game, the murderer known and not the accomplice: who else tells the murderer's story?
        hunt = len(cand) == 1 and len(pairs) > 1
        if hunt:
            m, mates = next(iter(cand)), {c for _, c in pairs}
            truth = {**fact, 2: fact[2] or 'NY'[male(m)]}                 # the murderer's sex is known now
            story = {q: obs['ans'][(m, q)] for q in framed if (m, q) in asked}         # the murderer tells it
            story.update({k[1]: obs['ans'][k] for k in asked if k[1] in framed and truth[k[1]] is not None
                          and obs['ans'][k] != truth[k[1]]})                        # so does whoever goes against a fact

        def worth(s, q, a):
            """What an answer can be worth, judged from what is known (a = the alibi of s, {} before the visit)."""
            if hunt and q not in framed: return 0                      # only the story can still tell the accomplice
            if hunt and truth[q] is not None:
                if s == m: return 0 if q in story else 6                # the story itself, to know what to listen for
                return 0 if s not in mates or story.get(q) == truth[q] else 10 if q in story else 5
            if q <= 8:                                                 # a fact of the murder
                if fact[q] is not None or q == 2 and len({male(c) for c in cand}) == 1: return 0
                if q in framed and heard[q]: return 7                  # heard, not yet sure: a second and third voice
                k = {1: 0, 3: 1, 8: 2}.get(q)                          # about the murderer's place: do they disagree?
                return 10 if k is None or len(spots) != 1 and len({v[k] for v in spots}) != 1 else 3
            place = a.get('place')
            if q in (13, 14):
                gun = fact[q - 8]                                      # where that gun lies
                if place and gun and place != gun or told(s, 12) == 'N': return 0   # not there: no prints to tell
                if q == weapon_q and sex in (None, male(s)) and len({c % 2 for c in cand}) > 1:   # parity still open
                    return 8 if place and place == gun else 5
                return 2 if weapon_q is None else 1 if s in cand else 0
            if q == 12:                                                # at a gun or not
                if place and fact[5] and fact[6] or told(s, 13) or told(s, 14): return 0
                return 4 if splits(s, 3) else 3 if s in cand else 1 if sex in (None, male(s)) else 0
            if inverted:
                if q == 9 and 'side' in a: return 0                    # the other side: known
                if {9: 'side', 10: 'area', 11: 'place'}[q] in a: return 8
                if s in visited: return 4
            elif {9: 'side', 10: 'area', 11: 'place'}[q] in a: return 5 if lies else 0  # the alibi said it already
            return 4 if splits(s, {9: 1, 10: 2, 11: 0}[q]) else 3 if s in cand else 0

        def questions(s, a):
            left = [q for q in CARDS[s] + (13, 14) if (s, q) not in asked]
            return sorted(left, key=lambda q: (-worth(s, q, a), q))

        def value(s):
            a = obs['alibi'][s] if s in visited else {}
            v = sum(worth(s, q, a) for q in questions(s, a)[:level])
            if s not in visited and not hunt: v += ((3 if inverted else 6) if s in cand else 2) + 3 * splits(s, 0, 1, 2)   # the alibi itself
            return (v, s not in visited, -s) if hunt else (v, -s)  # the accomplice: more likely among those not heard yet

        open_ = [s for s in people if s not in visited or questions(s, {}) and not once]
        if not open_:
            return None
        s = max(open_, key=value)             # when nothing is worth anything, this still asks what is left
        visited.add(s)
        qs = questions(s, obs['alibi'][s])[:level]                 # chosen after hearing the alibi
        asked.update((s, q) for q in qs)
        worlds = {}
        pairs = set()
        cand = (sus or (lie_suspects if lies else frame_suspects if framed else suspects))(
            partial(obs, asked, visited), worlds=worlds, **({'pairs': pairs} if framed and not sus else {}))
        if trace is not None: trace.append((s, qs, len(cand)))
        if len(cand) == 1 and (len(pairs) == 1 or not framed or sus):
            return turn
    return None


def case_par(case, level):
    """Par of a case as the game holds it (a dict, perhaps through JSON); None if the routine does not get there."""
    from rules import observe
    if case.get('inverted'):
        from liar import liar_suspects
        return methodical(observe(case)[0], level, sus=liar_suspects, inverted=True)
    return methodical(observe(case)[0], level, lies=bool(case.get('lies')), framed=FRAMED if case.get('frame') else ())


def ideal(obs, level, cap=40):
    """Greedy with foresight: each turn take the suspect and questions that leave the fewest candidates."""
    from itertools import combinations
    people = sorted(obs['alibi'])
    visited, asked = set(), set()
    for turn in range(1, cap + 1):
        best = None
        for s in people:
            left = [q for q in CARDS[s] + (13, 14) if (s, q) not in asked]
            if not left and s in visited: continue
            for qs in combinations(left, min(level, len(left))):
                n = len(suspects(partial(obs, asked | {(s, q) for q in qs}, visited | {s}),
                                 limit=None if best is None else best[0]))
                if best is None or n < best[0]: best = (n, s, qs)
                if n == 1: break
            if best and best[0] == 1: break
        n, s, qs = best
        visited.add(s); asked.update((s, q) for q in qs)
        if n == 1:
            return turn
    return None


def run(job):
    import random
    from rules import observe, from_ram
    from solver import random_case
    kind, arg, level, want_ideal = job
    case = random_case(random.Random(arg)) if kind == 'fair' else from_ram(arg)
    obs, _ = observe(case)
    return methodical(obs, level), ideal(obs, level) if want_ideal else None


if __name__ == '__main__':
    import json, os, sys
    if sys.argv[1] == 'case':
        print(case_par(json.loads(sys.argv[2]), int(sys.argv[3]))); sys.exit()
    from collections import Counter
    from multiprocessing import Pool
    args = [a for a in sys.argv[1:] if a != 'ideal']; want_ideal = 'ideal' in sys.argv
    kind = args[0]; n = int(args[1]) if len(args) > 1 else 100; levels = [int(args[2])] if len(args) > 2 else [3, 2, 1]
    here = os.path.dirname(os.path.abspath(__file__))
    if kind == 'classic':
        rams = [[int(c, 16) for c in json.loads(l)['ram']] for l in open(os.path.join(here, '..', 'emu', 'sweep1.jsonl'))]
    for level in levels:
        jobs = [(kind, i if kind == 'fair' else rams[i], level, want_ideal) for i in range(n)]
        with Pool(2) as p:
            res = p.map(run, jobs, chunksize=2)
        for name, k in (('methodical', 0), ('ideal', 1)):
            v = sorted(r[k] for r in res if r[k] is not None)
            if not v: continue
            c = Counter(v)
            print('%s level %d %-10s: %d cases, turns min %d  median %d  mean %.1f  max %d   %s' % (
                kind, level, name, len(v), v[0], v[len(v) // 2], sum(v) / len(v), v[-1],
                ' '.join('%d:%d' % kv for kv in sorted(c.items()))), flush=True)
