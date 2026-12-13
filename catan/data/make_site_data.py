#!/usr/bin/env python3
"""Build catan/data.js and catan/data.json from catan/data/games.json.

One object in games.json is one game. Re-run after any edit:

    python3 make_site_data.py
"""
import json
import os
from itertools import combinations

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = os.path.dirname(HERE)
SETTLEMENT_VP = 1
CITY_VP = 2
LONGEST_ROAD_VP = 2
LARGEST_ARMY_VP = 2

INT_FIELDS = (
    'settlements', 'cities', 'roads', 'longest_road_length', 'knights',
    'year_of_plenty', 'road_building', 'monopoly', 'vp_cards', 'vp_total',
)
BOOL_FIELDS = ('longest_road', 'largest_army')
REQUIRED = ('id',) + INT_FIELDS + BOOL_FIELDS
# Averages. dev_cards is derived and is null when any component was not recorded.
AVG_KEYS = (
    'settlements', 'cities', 'building_vp', 'roads', 'longest_road_length',
    'knights', 'year_of_plenty', 'road_building', 'monopoly', 'dev_cards',
    'vp_cards', 'longest_road_vp', 'largest_army_vp', 'total',
)
DEV_PARTS = ('knights', 'year_of_plenty', 'road_building', 'monopoly')
VP_PARTS = ('building_vp', 'longest_road_vp', 'largest_army_vp', 'vp_cards')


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


def opt_bool(value, field, who):
    if value is None:
        return None
    if not isinstance(value, bool):
        raise SystemExit(f'{who}: {field} must be true, false or null, got {value!r}')
    return value


def card_vp(held, points, field, who):
    held = opt_bool(held, field, who)
    if held is None:
        return None, None
    return held, points if held else 0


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
        raise SystemExit(f'{who}: color must be a name such as "Blue", or omitted')
    nums = {k: opt_int(raw[k], k, who) for k in INT_FIELDS}
    longest_road, longest_road_vp = card_vp(raw['longest_road'], LONGEST_ROAD_VP, 'longest_road', who)
    largest_army, largest_army_vp = card_vp(raw['largest_army'], LARGEST_ARMY_VP, 'largest_army', who)
    if nums['settlements'] is None or nums['cities'] is None:
        building = None
    else:
        building = nums['settlements'] * SETTLEMENT_VP + nums['cities'] * CITY_VP
    dev_parts = [nums[k] for k in DEV_PARTS]
    dev_cards = None if any(v is None for v in dev_parts) else sum(dev_parts)
    vp_parts = [building, longest_road_vp, largest_army_vp, nums['vp_cards']]
    if any(v is None for v in vp_parts):
        if nums['vp_total'] is None:
            raise SystemExit(f'{who}: vp_total is required when a VP source was not recorded')
        total = nums['vp_total']
    else:
        total = sum(vp_parts)
        if nums['vp_total'] != total:
            raise SystemExit(
                f'{who}: settlements + 2*cities + longest road + largest army + vp cards = {total}, '
                f'but vp_total is {nums["vp_total"]}'
            )
    return {
        'id': pid,
        'color': color,
        'settlements': nums['settlements'],
        'cities': nums['cities'],
        'building_vp': building,
        'roads': nums['roads'],
        'longest_road_length': nums['longest_road_length'],
        'longest_road': longest_road,
        'longest_road_vp': longest_road_vp,
        'knights': nums['knights'],
        'largest_army': largest_army,
        'largest_army_vp': largest_army_vp,
        'year_of_plenty': nums['year_of_plenty'],
        'road_building': nums['road_building'],
        'monopoly': nums['monopoly'],
        'dev_cards': dev_cards,
        'vp_cards': nums['vp_cards'],
        'total': total,
    }


def held_stat(rows, key):
    known = [r[key] for r in rows if r[key] is not None]
    held = sum(1 for v in known if v)
    return {
        'held': held,
        'known': len(known),
        'pct': None if not known else round(100 * held / len(known), 1),
    }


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
        raise SystemExit('catan/data/games.json has no games')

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
        if not isinstance(players_raw, list) or not players_raw:
            raise SystemExit(f'{date}: players must be a non-empty list')
        rows = []
        seen_players = set()
        for i, p in enumerate(players_raw, 1):
            if not isinstance(p, dict):
                raise SystemExit(f'{date} player {i}: expected an object')
            who = f'{date} player {i} ({p.get("id", "?")})'
            row = player_row(p, who, names)
            if row['id'] in seen_players:
                raise SystemExit(f'{date}: {row["id"]} is listed twice')
            seen_players.add(row['id'])
            rows.append(row)
        photo = raw.get('photo')
        if photo is not None:
            if not isinstance(photo, str) or not photo:
                raise SystemExit(f'{date}: photo must be a path relative to catan/')
            if not os.path.isfile(os.path.join(SITE, photo)):
                raise SystemExit(f'{date}: photo not found at catan/{photo}')
        caption = raw.get('photo_caption')
        if caption is not None and not isinstance(caption, str):
            raise SystemExit(f'{date}: photo_caption must be a string')
        notes = raw.get('notes') or []
        if not isinstance(notes, list) or not all(isinstance(x, str) for x in notes):
            raise SystemExit(f'{date}: notes must be a list of strings')

        base = raw.get('id') or date
        if not isinstance(base, str) or not base:
            raise SystemExit(f'{date}: id must be a string')
        seen_ids[base] = seen_ids.get(base, 0) + 1
        gid = base if seen_ids[base] == 1 else f'{base}-{seen_ids[base]}'

        scored = [r for r in rows if r['total'] is not None]
        order = sorted(scored, key=lambda r: -r['total'])
        pos = {}
        for i, r in enumerate(order):
            if i and order[i - 1]['total'] == r['total']:
                pos[r['id']] = pos[order[i - 1]['id']]
            else:
                pos[r['id']] = i + 1
        top = order[0]['total'] if order else None
        winners = [r['id'] for r in order if r['total'] == top]
        totals = [r['total'] for r in order]
        for r in rows:
            others = [q['total'] for q in scored if q['id'] != r['id']]
            r['pos'] = pos.get(r['id'])
            r['win'] = r['id'] in winners
            r['margin'] = (r['total'] - max(others)) if (r['total'] is not None and others) else None
        games.append({
            'no': n,
            'id': gid,
            'date': date,
            'n': len(rows),
            'winners': winners,
            'win_margin': (totals[0] - totals[1]) if len(totals) > 1 else None,
            'photo': photo,
            'photo_caption': caption,
            'photo_alt': f'{caption or "Board"}, game {n}, {date}',
            'notes': notes,
            'players': rows,
        })

    appear = {pid: [] for g in games for r in g['players'] for pid in (r['id'],)}
    for g in games:
        for r in g['players']:
            appear[r['id']].append((g, r))

    all_rows = [r for g in games for r in g['players']]
    group = {
        'avg': {k: mean([r[k] for r in all_rows]) for k in AVG_KEYS},
        'held': {
            'longest_road': held_stat(all_rows, 'longest_road'),
            'largest_army': held_stat(all_rows, 'largest_army'),
        },
    }

    players = {}
    for pid, pairs in appear.items():
        totals = [r['total'] for _, r in pairs if r['total'] is not None]
        wins = sum(1 for _, r in pairs if r['win'])
        best = max(pairs, key=lambda item: (item[1]['total'] if item[1]['total'] is not None else -1, -item[0]['no']))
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
        players[pid] = {
            'id': pid,
            'name': names[pid],
            'games': len(pairs),
            'wins': wins,
            'win_pct': round(100 * wins / len(pairs), 1),
            'avg_vp': mean(totals),
            'best_vp': max(totals) if totals else None,
            'best_game': {
                'no': best[0]['no'],
                'date': best[0]['date'],
                'vp': best[1]['total'],
                'pos': best[1]['pos'],
                'n': best[0]['n'],
                'win': best[1]['win'],
                'margin': best[1]['margin'],
            } if best[1]['total'] is not None else None,
            'first_date': pairs[0][0]['date'],
            'last_date': pairs[-1][0]['date'],
            'colors': colors,
            'series': [
                {'no': g['no'], 'date': g['date'], 'vp': r['total'], 'pos': r['pos'], 'n': g['n'], 'win': r['win']}
                for g, r in pairs if r['total'] is not None
            ],
            'avg': {k: mean([r[k] for _, r in pairs]) for k in AVG_KEYS},
            'n': {k: sum(1 for _, r in pairs if r[k] is not None) for k in AVG_KEYS},
            'max': {k: max_stat(pairs, k) for k in AVG_KEYS},
            'held': {
                'longest_road': held_stat([r for _, r in pairs], 'longest_road'),
                'largest_army': held_stat([r for _, r in pairs], 'largest_army'),
            },
            'h2h': dict(sorted(h2h.items(), key=lambda kv: (-kv[1]['games'], names.get(kv[0], kv[0])))),
        }

    complete = [r for r in all_rows if all(r[k] is not None for k in VP_PARTS)]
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
        'highest_vp': record('total'),
        'longest_road_length': record('longest_road_length'),
        'most_roads': record('roads'),
        'most_knights': record('knights'),
        'composition': {
            'building': sum(r['building_vp'] for r in complete),
            'longest_road': sum(r['longest_road_vp'] for r in complete),
            'largest_army': sum(r['largest_army_vp'] for r in complete),
            'vp_cards': sum(r['vp_cards'] for r in complete),
            'total': sum(r['total'] for r in complete),
            'sheets': len(complete),
            'skipped': len(all_rows) - len(complete),
        },
        'rivalries': [
            {'a': a, 'b': b, 'games': rec['games'], 'a_wins': rec['a'], 'b_wins': rec['b'], 'ties': rec['t']}
            for (a, b), rec in sorted(pairs.items(), key=lambda kv: (-kv[1]['games'], kv[0]))
        ],
        'road_building_missing': any(r['road_building'] is None for r in all_rows),
    }

    out = {
        'generated_from': 'catan/data/games.json',
        'names': names,
        'vp': {
            'settlement': SETTLEMENT_VP,
            'city': CITY_VP,
            'longest_road': LONGEST_ROAD_VP,
            'largest_army': LARGEST_ARMY_VP,
        },
        'group': group,
        'games': games,
        'players': players,
        'insights': insights,
    }
    with open(os.path.join(SITE, 'data.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2)
        f.write('\n')
    with open(os.path.join(SITE, 'data.js'), 'w', encoding='utf-8') as f:
        f.write('// Generated by catan/data/make_site_data.py from catan/data/games.json. Do not edit by hand.\n')
        f.write('window.CATAN = ')
        json.dump(out, f, separators=(',', ':'))
        f.write(';\n')

    print(f'{len(games)} games, {len(all_rows)} scores -> catan/data.js')
    labels = (
        ('settlements', 'Settlements'),
        ('cities', 'Cities'),
        ('building_vp', 'Building VP'),
        ('roads', 'Roads'),
        ('longest_road_length', 'Longest road'),
        ('longest_road_vp', 'LR card'),
        ('knights', 'Knights'),
        ('largest_army_vp', 'LA card'),
        ('year_of_plenty', 'Year of Plenty'),
        ('road_building', 'Road Building'),
        ('monopoly', 'Monopoly'),
        ('vp_cards', 'VP cards'),
        ('total', 'Total'),
    )
    for g in games:
        print(f"#{g['no']} {g['date']} winners={','.join(names[w] for w in g['winners'])} margin={g['win_margin']}")
        head = ' '.join(f'{names[r["id"]]}:{r["color"] or "-"}' for r in g['players'])
        print(' ', head)
        for key, label in labels:
            cells = ' | '.join('NA' if r[key] is None else str(r[key]) for r in g['players'])
            print(f'  {label}: {cells}')


if __name__ == '__main__':
    main()
