"""Pure fitted manual research model. No trading or network dependencies."""
import math


def features(model, item, rarity, bonuses, stats, age=0):
    """Return shrinkage groups and numeric features, independent of bid and owner."""
    key = str(item)
    kind, d, a, armour, q, frequency = model['items'][key]
    damage, accuracy, protection, quality = stats
    axes = (protection,) if kind == 'Armor' else (damage, accuracy)
    if not all(v and math.isfinite(v) for v in (*axes, quality)):
        raise ValueError('Missing equipment statistics')
    names = '+'.join(n for n, v in bonuses)
    combo = rarity + ':' + names
    pair = key + ':' + combo
    n = model['counts'].get(pair, 0)
    multi = str(len(bonuses))
    values = []
    groups = [rarity, kind, key, rarity + kind, rarity + key, rarity + multi,
              names, combo, kind + combo, key + names, pair]
    for name, value in bonuses:
        token = rarity + ':' + name
        mean, sd, low, high = model['levels'][token]
        if not low <= value <= high:
            raise ValueError('Unobserved bonus level')
        values.append(round(2 * (value - mean) / sd))
        # Shared and item-specific effects with a joint interaction for pairs.
        groups.extend([name, token, token + ':' + str(float(value)), key + ':' + name])
    if len(bonuses) == 1:
        groups.extend([''] * 4)
    gaps = [round(((v or 0) - base) * scale) for v, base, scale in
            zip(stats, (d, a, armour, q), (2, 2, 4, .1))]
    period = min(12, max(0, age // 90))
    groups.extend([str(period), rarity + str(period), kind + str(period),
                   combo + ':' + str(period), pair + ':' + str([float(v) for _,v in bonuses])])
    numeric = gaps + [min(values), max(values), round(math.log2(1+n)),
                      frequency, int(multi), period, round(quality / 5)]
    groups.extend(str(x) for x in numeric[:6])
    return groups, numeric, n, combo


def leaf(tree, x):
    while isinstance(tree, list):
        col, split, left, right = tree
        tree = left if x[col] <= split else right
    return tree


def predict(model, inputs):
    groups, x, n, combo = inputs
    log_price = model['base'] + sum(t.get(k, 0) for t, k in zip(model['terms'], groups))
    raw = log_price + sum(leaf(t, x) for t in model['trees'])
    if 'centres' in model:
        # Same-model and complete joint bonus identity only. Shrink scarce levels.
        centre = model['centres'].get(groups[10])
        if centre:
            exact = centre[1].get(groups[23])
            if exact:
                weight = .75 if exact[1] >= 5 else .25
                raw += weight * (math.log(exact[0]) - raw)
    return round(math.exp(raw))


def bucket(rarity, count, n):
    if count == 2:
        return 'double'
    if rarity == 'red':
        return 'red'
    return rarity + (' sparse' if n < 20 else ' regular')
