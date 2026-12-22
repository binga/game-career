#!/usr/bin/env python3
"""Build istanbul/data.js and istanbul/data.json from istanbul/data/games.json.

One object in games.json is one game. Re-run after any edit:

    python3 make_site_data.py

Winner: most rubies. Ties break on most lira left, then most goods left, then
most bonus cards left. Players still level after that share the win.
"""
import json
import os
from itertools import combinations

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = os.path.dirname(HERE)

# Rubies that trigger the end of the game, by number of players (base game).
RUBY_TARGET = {2: 6, 3: 5, 4: 5, 5: 5}

RANK_KEYS = ('rubies', 'lira', 'goods', 'bonus_cards')
INT_FIELDS = ('rubies', 'lira', 'goods', 'bonus_cards', 'mosque_tiles', 'wheelbarrow_extensions')
REQUIRED = ('id',) + INT_FIELDS
AVG_KEYS = INT_FIELDS + ('pos',)
COLORS = ('Red', 'Yellow', 'Green', 'Blue', 'Purple')


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def opt_int(value, field, who):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise SystemExit(f'{who}: {field} must be an integer or null, got {value!r}')
    if value < 0:
        raise SystemExit(f'{who}: {field} is negative')
    return value


def player_row(raw, who, names):
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise SystemExit(f'{who}: missing {", ".join(missing)}')
    pid = raw['id']
    if not isinstance(pid, str) or not pid:
        raise SystemExit(f'{who}: id must be a player initial from data/players.json')
    if pid not in names:
        raise SystemExit(f'{who}: {pid} is not in data/players.json. Add the display name there first.')
    color = raw.get('color')
    if color is not None and (not isinstance(color, str) or not color.strip()):
        raise SystemExit(f'{who}: color must be a name such as "Red", or omitted')
    row = {'id': pid, 'color': color}
    row.update({k: opt_int(raw[k], k, who) for k in INT_FIELDS})
    return row


def rank_key(r):
    return tuple(r[k] for k in RANK_KEYS)


def cmp_rows(a, b):
    """-1 if a finished ahead of b, 1 if behind, 0 if level on every tie-breaker,
    None if the two cannot be compared because a deciding number is missing."""
    for k in RANK_KEYS:
        if a[k] is None or b[k] is None:
            return None
        if a[k] != b[k]:
            return -1 if a[k] > b[k] else 1
    return 0


def rank_game(rows, who):
    """Competition ranking (1, 2, 2, 4) on rubies and the tie-breakers."""
    pos = {}
    for r in rows:
        if r['rubies'] is None:
            pos[r['id']] = None
            continue
        ahead = 0
        for q in rows:
            if q is r or q['rubies'] is None:
                continue
            c = cmp_rows(q, r)
            if c is None:
                raise SystemExit(f'{who}: {q["id"]} and {r["id"]} are level on rubies but a tie-breaker is not recorded')
            if c < 0:
                ahead += 1
        pos[r['id']] = ahead + 1
    return pos


def max_stat(pairs, key):
    known = [(g, r) for g, r in pairs if r[key] is not None]
    if not known:
        return None
    g, r = max(known, key=lambda item: (item[1][key], -item[0]['no']))
    return {'value': r[key], 'no': g['no']}


def main():
    names = {k: v for k, v in load_json(os.path.join(ROOT, 'data', 'players.json')).items() if not str(k).startswith('_')}
    src = load_json(os.path.join(HERE, 'games.json'))
    raw_games = [g for g in src.get('games', []) if isinstance(g, dict)]
    if not raw_games:
        raise SystemExit('istanbul/data/games.json has no games')

    ordered = sorted(enumerate(raw_games), key=lambda item: (item[1].get('date') or '', item[0]))
    seen_ids = {}
    games = []
    for n, (original_index, raw) in enumerate(ordered, 1):
        date = raw.get('date')
        if not isinstance(date, str) or len(date) != 10 or date[4] != '-' or date[7] != '-':
            raise SystemExit(f'game {original_index + 1}: date must be YYYY-MM-DD')
        y, m, d = date.split('-')
        if not (y.isdigit() and m.isdigit() and d.isdigit()):
            raise SystemExit(f'{date}: date must be YYYY-MM-DD')
        players_raw = raw.get('players')
        if not isinstance(players_raw, list) or len(players_raw) < 2:
            raise SystemExit(f'{date}: players must list at least two players')
        rows, seen_players, seen_colors = [], set(), set()
        for i, p in enumerate(players_raw, 1):
            if not isinstance(p, dict):
                raise SystemExit(f'{date} player {i}: expected an object')
            who = f'{date} player {i} ({p.get("id", "?")})'
            row = player_row(p, who, names)
            if row['id'] in seen_players:
                raise SystemExit(f'{date}: {row["id"]} is listed twice')
            seen_players.add(row['id'])
            if row['color']:
                if row['color'] in seen_colors:
                    raise SystemExit(f'{date}: color {row["color"]} is used twice')
                seen_colors.add(row['color'])
            rows.append(row)
        notes = raw.get('notes') or []
        if not isinstance(notes, list) or not all(isinstance(x, str) for x in notes):
            raise SystemExit(f'{date}: notes must be a list of strings')

        base = raw.get('id') or date
        if not isinstance(base, str) or not base:
            raise SystemExit(f'{date}: id must be a string')
        seen_ids[base] = seen_ids.get(base, 0) + 1
        gid = base if seen_ids[base] == 1 else f'{base}-{seen_ids[base]}'

        pos = rank_game(rows, date)
        for r in rows:
            r['pos'] = pos[r['id']]
        override = raw.get('winner')
        if override is not None:
            if override not in seen_players:
                raise SystemExit(f'{date}: winner {override!r} did not play this game')
            winners = [override]
        else:
            winners = [r['id'] for r in rows if r['pos'] == 1]
        ranked = sorted([r for r in rows if r['pos'] is not None], key=lambda r: r['pos'])
        for r in rows:
            r['win'] = r['id'] in winners
            others = [q['rubies'] for q in rows if q['id'] != r['id'] and q['rubies'] is not None]
            r['ruby_margin'] = (r['rubies'] - max(others)) if (r['rubies'] is not None and others) else None
        win_margin = None
        if len(ranked) > 1:
            win_margin = ranked[0]['rubies'] - ranked[1]['rubies']
        # How the win was decided, for the game log.
        decided_by = None
        if len(ranked) > 1:
            for k in RANK_KEYS:
                if ranked[0][k] != ranked[1][k]:
                    decided_by = k
                    break
            if decided_by is None:
                decided_by = 'shared'
        # A two-player result overridden to someone else has no meaning for "decided by".
        if override is not None and winners != [r['id'] for r in rows if r['pos'] == 1]:
            decided_by = 'override'
        target = RUBY_TARGET.get(len(rows))
        top_rubies = ranked[0]['rubies'] if ranked else None
        games.append({
            'no': n,
            'id': gid,
            'date': date,
            'n': len(rows),
            'winners': winners,
            'winner_override': override is not None,
            'win_margin': win_margin,
            'decided_by': decided_by,
            'ruby_target': target,
            'reached_target': None if (target is None or top_rubies is None) else top_rubies >= target,
            'notes': notes,
            'players': rows,
        })

    appear = {}
    for g in games:
        for r in g['players']:
            appear.setdefault(r['id'], []).append((g, r))

    all_rows = [r for g in games for r in g['players']]
    group = {'avg': {k: mean([r[k] for r in all_rows]) for k in AVG_KEYS}}

    players = {}
    for pid, pairs in appear.items():
        rubies = [r['rubies'] for _, r in pairs if r['rubies'] is not None]
        wins = sum(1 for _, r in pairs if r['win'])
        best = max(pairs, key=lambda item: (item[1]['rubies'] if item[1]['rubies'] is not None else -1,
                                            item[1]['lira'] if item[1]['lira'] is not None else -1, -item[0]['no']))
        colors = []
        for _, r in pairs:
            if r['color'] and r['color'] not in colors:
                colors.append(r['color'])
        h2h = {}
        for g, r in pairs:
            if r['pos'] is None:
                continue
            for other in g['players']:
                if other['id'] == pid or other['pos'] is None:
                    continue
                rec = h2h.setdefault(other['id'], {'w': 0, 'l': 0, 't': 0, 'games': 0})
                rec['games'] += 1
                if r['pos'] < other['pos']:
                    rec['w'] += 1
                elif r['pos'] > other['pos']:
                    rec['l'] += 1
                else:
                    rec['t'] += 1
        positions = [r['pos'] for _, r in pairs if r['pos'] is not None]
        players[pid] = {
            'id': pid,
            'name': names[pid],
            'games': len(pairs),
            'wins': wins,
            'win_pct': round(100 * wins / len(pairs), 1),
            'avg_rubies': mean(rubies),
            'best_rubies': max(rubies) if rubies else None,
            'best_game': {
                'no': best[0]['no'],
                'date': best[0]['date'],
                'rubies': best[1]['rubies'],
                'pos': best[1]['pos'],
                'n': best[0]['n'],
                'win': best[1]['win'],
            } if best[1]['rubies'] is not None else None,
            'avg_pos': mean(positions),
            'first_date': pairs[0][0]['date'],
            'last_date': pairs[-1][0]['date'],
            'colors': colors,
            'series': [
                {'no': g['no'], 'date': g['date'], 'rubies': r['rubies'], 'pos': r['pos'], 'n': g['n'], 'win': r['win']}
                for g, r in pairs if r['rubies'] is not None
            ],
            'avg': {k: mean([r[k] for _, r in pairs]) for k in AVG_KEYS},
            'n': {k: sum(1 for _, r in pairs if r[k] is not None) for k in AVG_KEYS},
            'max': {k: max_stat(pairs, k) for k in INT_FIELDS},
            'h2h': dict(sorted(h2h.items(), key=lambda kv: (-kv[1]['games'], names.get(kv[0], kv[0])))),
        }

    pairs = {}
    for g in games:
        scored = [r for r in g['players'] if r['pos'] is not None]
        for x, y in combinations(sorted(scored, key=lambda r: r['id']), 2):
            rec = pairs.setdefault((x['id'], y['id']), {'games': 0, 'a': 0, 'b': 0, 't': 0})
            rec['games'] += 1
            if x['pos'] < y['pos']:
                rec['a'] += 1
            elif x['pos'] > y['pos']:
                rec['b'] += 1
            else:
                rec['t'] += 1

    def record(key):
        known = [(g, r) for g in games for r in g['players'] if r[key] is not None]
        if not known:
            return []
        best = max(r[key] for _, r in known)
        return [
            {'player': r['id'], 'value': r[key], 'no': g['no'], 'date': g['date']}
            for g, r in known if r[key] == best
        ]

    insights = {
        'n_games': len(games),
        'n_rows': len(all_rows),
        'date_range': [games[0]['date'], games[-1]['date']],
        'most_rubies': record('rubies'),
        'most_lira': record('lira'),
        'most_goods': record('goods'),
        'most_mosque_tiles': record('mosque_tiles'),
        'tiebreaks': sum(1 for g in games if g['decided_by'] not in (None, 'rubies')),
        'rivalries': [
            {'a': a, 'b': b, 'games': rec['games'], 'a_wins': rec['a'], 'b_wins': rec['b'], 'ties': rec['t']}
            for (a, b), rec in sorted(pairs.items(), key=lambda kv: (-kv[1]['games'], kv[0]))
        ],
    }

    out = {
        'generated_from': 'istanbul/data/games.json',
        'names': names,
        'ruby_target': {str(k): v for k, v in RUBY_TARGET.items()},
        'tiebreak_order': list(RANK_KEYS),
        'group': group,
        'games': games,
        'players': players,
        'insights': insights,
    }
    with open(os.path.join(SITE, 'data.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2)
        f.write('\n')
    with open(os.path.join(SITE, 'data.js'), 'w', encoding='utf-8') as f:
        f.write('// Generated by istanbul/data/make_site_data.py from istanbul/data/games.json. Do not edit by hand.\n')
        f.write('window.ISTANBUL = ')
        json.dump(out, f, separators=(',', ':'))
        f.write(';\n')

    print(f'{len(games)} games, {len(all_rows)} scores -> istanbul/data.js')
    labels = (
        ('rubies', 'Rubies'),
        ('lira', 'Lira left'),
        ('goods', 'Goods left'),
        ('bonus_cards', 'Bonus cards left'),
        ('mosque_tiles', 'Mosque tiles'),
        ('wheelbarrow_extensions', 'Wheelbarrow extensions'),
        ('pos', 'Finish'),
    )
    for g in games:
        print(f"#{g['no']} {g['date']} winners={','.join(names[w] for w in g['winners'])} decided_by={g['decided_by']}")
        print(' ', ' '.join(f'{names[r["id"]]}:{r["color"] or "-"}' for r in g['players']))
        for key, label in labels:
            print(f'  {label}: ' + ' | '.join('NA' if r[key] is None else str(r[key]) for r in g['players']))


if __name__ == '__main__':
    main()
