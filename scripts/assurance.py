"""Versioned assurance policy for new CASEs; never silently upgrade legacy tasks."""
from common import jload


def policy(ctx):
    return (jload(ctx.spec('task.json'), {}) or {}).get('assurance') or {}


def enabled(ctx, feature):
    p = policy(ctx)
    task = jload(ctx.spec('task.json'), {}) or {}
    return task.get('status') == 'ready' and p.get('schema') == 1 and p.get(feature) is True
