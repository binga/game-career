#!/usr/bin/env python3
"""Build jaipur/data.js and jaipur/data.json from jaipur/data/games.json.

One object in games.json is one match. Re-run after any edit:

    python3 make_site_data.py

Jaipur is 2 players, best of 3 rounds. The higher score wins a round.
The first player to 2 round wins wins the match. Round 3 is omitted when
one player already has 2 round wins. Round scores include the 5-point
camel token. Ties on a round score need a recorded round winner.
"""
import json
import os
from itertools import combinations

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = os.path.dirname(HERE)

CAMEL_POINTS = 5
ROUNDS_TO_WIN = 2
MAX_ROUNDS = 3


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


def player_id(raw, who, names):
    if not isinstance(raw, dict):
        raise SystemExit(f'{who}: expected an object')
    pid = raw.get('id')
    if not isinstance(pid, str) or not pid:
        raise SystemExit(f'{who}: id must be a player initial from data/players.json')
    if pid not in names:
        raise SystemExit(f'{who}: {pid} is not in data/players.json. Add the display name there first.')
    return pid


def round_winner(scores, ids, recorded, who):
    a, b = ids
    sa, sb = scores[a], scores[b]
    if recorded is not None:
        if recorded not in ids:
            raise SystemExit(f'{who}: round winner {recorded!r} did not play this match')
        return [recorded], 'override'
    if sa is None or sb is None:
        return [], None
    if sa > sb:
        return [a], 'score'
    if sb > sa:
        return [b], 'score'
    raise SystemExit(f'{who}: scores are tied at {sa}. Record "winner" for that round.')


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
        raise SystemExit('jaipur/data/games.json has no games')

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
        if not isinstance(players_raw, list) or len(players_raw) != 2:
            raise SystemExit(f'{date}: Jaipur is a 2-player game, so players must list exactly two players')
        ids, seen_players = [], set()
        for i, p in enumerate(players_raw, 1):
            who = f'{date} player {i} ({(p or {}).get("id", "?") if isinstance(p, dict) else "?"})'
            pid = player_id(p, who, names)
            if pid in seen_players:
                raise SystemExit(f'{date}: {pid} is listed twice')
            seen_players.add(pid)
            ids.append(pid)

        rounds_raw = raw.get('rounds')
        if not isinstance(rounds_raw, list) or not rounds_raw:
            raise SystemExit(f'{date}: rounds must list the rounds that were played')
        if len(rounds_raw) > MAX_ROUNDS:
            raise SystemExit(f'{date}: Jaipur is best of 3, so there cannot be more than 3 rounds')

        rounds = []
        round_wins = {pid: 0 for pid in ids}
        for i, rnd in enumerate(rounds_raw, 1):
            who = f'{date} round {i}'
            if not isinstance(rnd, dict):
                raise SystemExit(f'{who}: expected an object')
            scores_raw = rnd.get('scores')
            if not isinstance(scores_raw, dict):
                raise SystemExit(f'{who}: scores must be an object keyed by player id')
            extra = [k for k in scores_raw if k not in seen_players]
            if extra:
                raise SystemExit(f'{who}: scores include {extra[0]}, who did not play this match')
            missing = [pid for pid in ids if pid not in scores_raw]
            if missing:
                raise SystemExit(f'{who}: missing score for {missing[0]}')
            scores = {pid: opt_int(scores_raw[pid], 'score', f'{who} {pid}') for pid in ids}
            camel = rnd.get('camel')
            if camel is not None:
                if camel not in seen_players:
                    raise SystemExit(f'{who}: camel {camel!r} did not play this match')
                holder_score = scores[camel]
                if holder_score is not None and holder_score < CAMEL_POINTS:
                    raise SystemExit(f'{who}: {camel} took the camel token, so the score should include those {CAMEL_POINTS} points')
            camel_tie = rnd.get('camel_tie', False)
            if not isinstance(camel_tie, bool) or (camel_tie and camel is not None):
                raise SystemExit(f'{who}: camel_tie must be a boolean and cannot be true when a player took the camel token')
            recorded = rnd.get('winner')
            winners, decided_by = round_winner(scores, ids, recorded, who)
            for pid in winners:
                round_wins[pid] += 1
            margin = None
            if scores[ids[0]] is not None and scores[ids[1]] is not None:
                margin = abs(scores[ids[0]] - scores[ids[1]])
            rounds.append({
                'no': i,
                'scores': scores,
                'camel': camel,
                **({'camel_tie': True} if camel_tie else {}),
                'winners': winners,
                'decided_by': decided_by,
                'margin': margin,
            })
            leader = max(round_wins.values())
            if leader >= ROUNDS_TO_WIN and i < len(rounds_raw):
                raise SystemExit(f'{date}: a player already had {ROUNDS_TO_WIN} round wins after round {i}, so later rounds should be omitted')

        if max(round_wins.values()) < ROUNDS_TO_WIN:
            known_round_winners = all(r['winners'] for r in rounds)
            if known_round_winners:
                raise SystemExit(f'{date}: nobody has {ROUNDS_TO_WIN} round wins yet. Record the remaining round, or a winner override.')

        notes = raw.get('notes') or []
        if not isinstance(notes, list) or not all(isinstance(x, str) for x in notes):
            raise SystemExit(f'{date}: notes must be a list of strings')

        base = raw.get('id') or date
        if not isinstance(base, str) or not base:
            raise SystemExit(f'{date}: id must be a string')
        seen_ids[base] = seen_ids.get(base, 0) + 1
        gid = base if seen_ids[base] == 1 else f'{base}-{seen_ids[base]}'

        override = raw.get('winner')
        if override is not None:
            if override not in seen_players:
                raise SystemExit(f'{date}: winner {override!r} did not play this match')
            winners = [override]
        else:
            winners = [pid for pid in ids if round_wins[pid] >= ROUNDS_TO_WIN]
            if not winners and all(r['winners'] for r in rounds):
                raise SystemExit(f'{date}: could not decide a match winner from the rounds')

        rows = []
        for pid in ids:
            scores = [r['scores'][pid] for r in rounds]
            known = [s for s in scores if s is not None]
            total = sum(known) if len(known) == len(scores) else None
            camels = sum(1 for r in rounds if r['camel'] == pid)
            camel_known = sum(1 for r in rounds if r['camel'] is not None or r.get('camel_tie'))
            rows.append({
                'id': pid,
                'rounds': scores,
                'round_wins': round_wins[pid],
                'total': total,
                'camels': camels if camel_known == len(rounds) else (camels if camel_known else None),
                'camel_rounds': camel_known,
                'win': pid in winners,
            })
        for r in rows:
            others = [q['round_wins'] for q in rows if q['id'] != r['id']]
            r['pos'] = 1 if r['win'] else (2 if winners else None)
            r['round_margin'] = (r['round_wins'] - max(others)) if others else None
            other_totals = [q['total'] for q in rows if q['id'] != r['id'] and q['total'] is not None]
            r['total_margin'] = (r['total'] - max(other_totals)) if (r['total'] is not None and other_totals) else None

        ranked = sorted(rows, key=lambda r: (-(r['round_wins']), -(r['total'] if r['total'] is not None else -1)))
        win_margin = None
        total_margin = None
        if ranked[0]['total'] is not None and ranked[1]['total'] is not None:
            total_margin = ranked[0]['total'] - ranked[1]['total']
        if winners:
            loser_wins = min(r['round_wins'] for r in rows if r['id'] not in winners) if any(r['id'] not in winners for r in rows) else 0
            win_margin = max(r['round_wins'] for r in rows if r['id'] in winners) - loser_wins
        sweep = bool(winners) and len(rounds) == 2 and max(round_wins.values()) == 2
        camel_sweep = None
        if all(r['camel'] is not None for r in rounds):
            camel_sweep = rounds[0]['camel'] if all(r['camel'] == rounds[0]['camel'] for r in rounds) else None

        games.append({
            'no': n,
            'id': gid,
            'date': date,
            'n': 2,
            'winners': winners,
            'winner_override': override is not None,
            'round_wins': {pid: round_wins[pid] for pid in ids},
            'rounds_played': len(rounds),
            'win_margin': win_margin,
            'total_margin': total_margin,
            'sweep': sweep,
            'camel_sweep': camel_sweep,
            'notes': notes,
            'rounds': rounds,
            'players': rows,
        })

    appear = {}
    for g in games:
        for r in g['players']:
            appear.setdefault(r['id'], []).append((g, r))

    all_rows = [r for g in games for r in g['players']]
    all_round_scores = [s for r in all_rows for s in r['rounds'] if s is not None]
    group = {
        'avg': {
            'total': mean([r['total'] for r in all_rows]),
            'round': mean(all_round_scores),
            'round_wins': mean([r['round_wins'] for r in all_rows]),
            'camels': mean([r['camels'] for r in all_rows]),
            'pos': mean([r['pos'] for r in all_rows]),
        }
    }

    players = {}
    for pid, pairs in appear.items():
        totals = [r['total'] for _, r in pairs if r['total'] is not None]
        round_scores = [s for _, r in pairs for s in r['rounds'] if s is not None]
        wins = sum(1 for _, r in pairs if r['win'])
        best = max(pairs, key=lambda item: (item[1]['total'] if item[1]['total'] is not None else -1, -item[0]['no']))
        best_round = None
        for g, r in pairs:
            for i, score in enumerate(r['rounds'], 1):
                if score is None:
                    continue
                if best_round is None or score > best_round['score'] or (score == best_round['score'] and g['no'] < best_round['no']):
                    best_round = {'score': score, 'no': g['no'], 'round': i, 'date': g['date']}
        h2h = {}
        for g, r in pairs:
            if r['pos'] is None:
                continue
            for other in g['players']:
                if other['id'] == pid or other['pos'] is None:
                    continue
                rec = h2h.setdefault(other['id'], {'w': 0, 'l': 0, 't': 0, 'games': 0, 'rounds_w': 0, 'rounds_l': 0})
                rec['games'] += 1
                rec['rounds_w'] += r['round_wins']
                rec['rounds_l'] += other['round_wins']
                if r['pos'] < other['pos']:
                    rec['w'] += 1
                elif r['pos'] > other['pos']:
                    rec['l'] += 1
                else:
                    rec['t'] += 1
        positions = [r['pos'] for _, r in pairs if r['pos'] is not None]
        rounds_played = sum(len(r['rounds']) for _, r in pairs)
        round_wins = sum(r['round_wins'] for _, r in pairs)
        camels = [r['camels'] for _, r in pairs if r['camels'] is not None]
        players[pid] = {
            'id': pid,
            'name': names[pid],
            'games': len(pairs),
            'wins': wins,
            'win_pct': round(100 * wins / len(pairs), 1),
            'avg_total': mean(totals),
            'best_total': max(totals) if totals else None,
            'avg_round': mean(round_scores),
            'best_round': best_round['score'] if best_round else None,
            'best_round_game': best_round,
            'best_game': {
                'no': best[0]['no'],
                'date': best[0]['date'],
                'total': best[1]['total'],
                'round_wins': best[1]['round_wins'],
                'pos': best[1]['pos'],
                'win': best[1]['win'],
            } if best[1]['total'] is not None else None,
            'round_wins': round_wins,
            'rounds_played': rounds_played,
            'round_win_pct': round(100 * round_wins / rounds_played, 1) if rounds_played else None,
            'camels': sum(camels) if camels else (0 if any(r['camels'] == 0 for _, r in pairs) else None),
            'camel_pct': round(100 * sum(camels) / sum(len(r['rounds']) for _, r in pairs if r['camels'] is not None), 1) if camels else None,
            'sweeps': sum(1 for g, r in pairs if r['win'] and g['sweep']),
            'avg_pos': mean(positions),
            'first_date': pairs[0][0]['date'],
            'last_date': pairs[-1][0]['date'],
            'series': [
                {
                    'no': g['no'],
                    'date': g['date'],
                    'total': r['total'],
                    'round_wins': r['round_wins'],
                    'camels': r['camels'],
                    'pos': r['pos'],
                    'win': r['win'],
                    'rounds': r['rounds'],
                }
                for g, r in pairs if r['total'] is not None
            ],
            'avg': {
                'total': mean(totals),
                'round': mean(round_scores),
                'round_wins': mean([r['round_wins'] for _, r in pairs]),
                'camels': mean(camels),
                'pos': mean(positions),
            },
            'n': {
                'total': len(totals),
                'round': len(round_scores),
                'round_wins': len(pairs),
                'camels': len(camels),
                'pos': len(positions),
            },
            'max': {
                'total': max_stat(pairs, 'total'),
                'round_wins': max_stat(pairs, 'round_wins'),
                'camels': max_stat(pairs, 'camels'),
            },
            'h2h': dict(sorted(h2h.items(), key=lambda kv: (-kv[1]['games'], names.get(kv[0], kv[0])))),
        }

    pairs = {}
    for g in games:
        scored = [r for r in g['players'] if r['pos'] is not None]
        for x, y in combinations(sorted(scored, key=lambda r: r['id']), 2):
            rec = pairs.setdefault((x['id'], y['id']), {'games': 0, 'a': 0, 'b': 0, 't': 0, 'a_rounds': 0, 'b_rounds': 0})
            rec['games'] += 1
            rec['a_rounds'] += x['round_wins']
            rec['b_rounds'] += y['round_wins']
            if x['pos'] < y['pos']:
                rec['a'] += 1
            elif x['pos'] > y['pos']:
                rec['b'] += 1
            else:
                rec['t'] += 1

    def record_match(key):
        known = [(g, r) for g in games for r in g['players'] if r[key] is not None]
        if not known:
            return []
        best = max(r[key] for _, r in known)
        return [
            {'player': r['id'], 'value': r[key], 'no': g['no'], 'date': g['date']}
            for g, r in known if r[key] == best
        ]

    round_records = []
    for g in games:
        for rnd in g['rounds']:
            for pid, score in rnd['scores'].items():
                if score is not None:
                    round_records.append({'player': pid, 'value': score, 'no': g['no'], 'date': g['date'], 'round': rnd['no']})
    highest_round = []
    if round_records:
        best = max(r['value'] for r in round_records)
        highest_round = [r for r in round_records if r['value'] == best]

    closest_round = None
    known_rounds = [(g, rnd) for g in games for rnd in g['rounds'] if rnd['margin'] is not None]
    if known_rounds:
        g, rnd = min(known_rounds, key=lambda item: (item[1]['margin'], item[0]['no'], item[1]['no']))
        closest_round = {
            'margin': rnd['margin'],
            'no': g['no'],
            'date': g['date'],
            'round': rnd['no'],
            'winners': rnd['winners'],
            'scores': rnd['scores'],
        }

    insights = {
        'n_games': len(games),
        'n_rows': len(all_rows),
        'n_rounds': sum(g['rounds_played'] for g in games),
        'date_range': [games[0]['date'], games[-1]['date']],
        'highest_total': record_match('total'),
        'highest_round': highest_round,
        'most_camels': record_match('camels'),
        'closest_round': closest_round,
        'sweeps': sum(1 for g in games if g['sweep']),
        'camel_sweeps': sum(1 for g in games if g['camel_sweep']),
        'rivalries': [
            {
                'a': a, 'b': b, 'games': rec['games'],
                'a_wins': rec['a'], 'b_wins': rec['b'], 'ties': rec['t'],
                'a_rounds': rec['a_rounds'], 'b_rounds': rec['b_rounds'],
            }
            for (a, b), rec in sorted(pairs.items(), key=lambda kv: (-kv[1]['games'], kv[0]))
        ],
    }

    out = {
        'generated_from': 'jaipur/data/games.json',
        'names': names,
        'camel_points': CAMEL_POINTS,
        'rounds_to_win': ROUNDS_TO_WIN,
        'group': group,
        'games': games,
        'players': players,
        'insights': insights,
    }
    with open(os.path.join(SITE, 'data.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2)
        f.write('\n')
    with open(os.path.join(SITE, 'data.js'), 'w', encoding='utf-8') as f:
        f.write('// Generated by jaipur/data/make_site_data.py from jaipur/data/games.json. Do not edit by hand.\n')
        f.write('window.JAIPUR = ')
        json.dump(out, f, separators=(',', ':'))
        f.write(';\n')

    print(f'{len(games)} games, {len(all_rows)} scores -> jaipur/data.js')
    for g in games:
        print(f"#{g['no']} {g['date']} winners={','.join(names[w] for w in g['winners'])} rounds={g['rounds_played']} score={g['round_wins']}")
        for rnd in g['rounds']:
            camel = names[rnd['camel']] if rnd['camel'] else ('tie' if rnd.get('camel_tie') else 'NA')
            scores = ' | '.join(
                f"{names[pid]}:{'NA' if rnd['scores'][pid] is None else rnd['scores'][pid]}"
                for pid in [p['id'] for p in g['players']]
            )
            print(f"  Round {rnd['no']}: {scores}  camel={camel}  winner={','.join(names[w] for w in rnd['winners']) or 'NA'}")
        print('  Total: ' + ' | '.join(
            f"{names[r['id']]}:{'NA' if r['total'] is None else r['total']}" for r in g['players']
        ))


if __name__ == '__main__':
    main()
