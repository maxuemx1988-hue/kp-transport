"""Read-only parser for validation sections. Text/JSON/numbers are never evaluated.

A case is an enclosing card with its own h3. Its nested variance table, size card,
notes and units stay scoped to that card. No nearest-table/nearest-size inference.
"""
import json
import math
import re
from html.parser import HTMLParser


class Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def text(self):
        return ''.join(c.text() if isinstance(c, Node) else c for c in self.children)

    def find(self, tag):
        for child in self.children:
            if isinstance(child, Node):
                if child.tag == tag:
                    yield child
                yield from child.find(tag)


class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('root')
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in ('br', 'hr', 'img', 'input', 'meta', 'link', 'source', 'wbr'):
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack = self.stack[:i]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def number(value):
    try:
        x = float(str(value).strip())
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None


def measure_unit(value, variance=False):
    text = str(value or '').strip().lower().replace('²', '2').replace('⁴', '4')
    text = re.sub(r'[\s^{}]', '', text)
    text = text.replace('(e2/h)2', 'e4/h2').replace('(', '').replace(')', '')
    match = re.fullmatch(r'(?:(\d+(?:\.\d+)?)\*?)?(e4/h2|e2/h)', text)
    if not match or (match[2] == 'e4/h2') != variance:
        return None
    factor = float(match[1] or 1)
    return factor if factor > 0 and math.isfinite(factor) else None


def _rows(table):
    return [[' '.join(c.text().split()) for c in row.children
             if isinstance(c, Node) and c.tag in ('td', 'th')]
            for row in table.find('tr')]


def _field(text, name):
    match = re.search(r'(?:^|\n)' + re.escape(name) + r'\s*[:：]\s*([^\n]+)', text, re.I)
    return match[1].strip() if match else None


def _metadata(card):
    # Small divs carry protocol. Do not include table cells, evidence labels,
    # review controls, unrelated cards or expected numeric ordinates.
    return '\n'.join(n.text() for n in card.find('div')
                     if 'small' in n.attrs.get('class', '').split()
                     and not any(True for _ in n.find('table')))


def parse(raw, include_results=False):
    doc = Document()
    doc.feed(raw.decode('utf-8', 'replace'))
    cards = []
    section = None
    for heading in doc.root.find('h2'):
        title = heading.text().strip().lower()
        if title in ('验证case', 'validation cases', 'validation case'):
            section = heading
            break
    if section is None:
        return []
    siblings = section.parent.children
    for node in siblings[siblings.index(section)+1:]:
        if not isinstance(node, Node):
            continue
        if node.tag == 'h2':
            break
        headings = list(node.find('h3'))
        if not headings:
            continue
        # Nested cards have no own h3; each outer series is independent.
        for h3 in headings:
            card = h3.parent
            title = h3.text().strip()
            case_id = title.split('·', 1)[0].strip()
            metadata = _metadata(card)
            raw_size = _field(metadata, 'system_size')
            try:
                size = json.loads(raw_size) if raw_size else None
            except (ValueError, TypeError):
                size = None
            series = {'case_id': case_id, 'title': title, 'metadata': metadata,
                      'system_size': size, 'axis': None, 'points': [], 'issues': [], 'metrics': []}
            # Use primary table (direct child of the series card). Nested variance
            # duplicates are audited but never counted as independent references.
            primary = next((n for n in card.children if isinstance(n, Node) and n.tag == 'table'), None)
            if primary is None:
                series['issues'].append('primary validation table missing')
                cards.append(series)
                continue
            rows = _rows(primary)
            if not rows:
                series['issues'].append('primary validation table empty')
                cards.append(series)
                continue
            header = rows[0]
            series['axis'] = header[0] if header else None
            mapping = {}
            for i, label in enumerate(header):
                key = label.lower().replace(' ', '')
                if key in ('variance', 'varg', 'var(g)'):
                    mapping[i] = 'variance_G'
                elif key in ('deltag', 'δg', 'rmsg', 'rms_deltag'):
                    mapping[i] = 'delta_G'
                elif key in ('⟨g⟩', 'meang', 'mean_g'):
                    mapping[i] = 'mean_G'
            series['metrics'] = list(mapping.values())
            unit_col = next((i for i, name in enumerate(header) if name.lower() == 'unit'), None)
            variance_scale = measure_unit(_field(metadata, 'variance_unit'), True)
            seen = set()
            for row in rows[1:]:
                if not row or number(row[0]) is None:
                    continue
                x = number(row[0])
                if x in seen:
                    series['issues'].append('duplicate axis value in validation case')
                seen.add(x)
                unit = row[unit_col] if unit_col is not None and unit_col < len(row) else None
                amplitude_scale = measure_unit(unit)
                point = {'x': x, 'amplitude_scale': amplitude_scale,
                         'variance_scale': variance_scale or measure_unit(unit, True)}
                if include_results:
                    for i, field in mapping.items():
                        value = number(row[i]) if i < len(row) else None
                        point[field] = value
                series['points'].append(point)
            # Check consistency of duplicate nested variance rows only posthoc.
            if include_results:
                for table in card.find('table'):
                    if table is primary:
                        continue
                    duplicate = _rows(table)
                    if duplicate and duplicate[0][:2] == [series['axis'], 'variance']:
                        expected = {number(r[0]): number(r[1]) for r in duplicate[1:] if len(r) > 1}
                        for point in series['points']:
                            value = expected.get(point['x'])
                            if value is not None and point.get('variance_G') is not None and not math.isclose(value, point['variance_G'], rel_tol=1e-10, abs_tol=1e-12):
                                series['issues'].append('nested variance table conflicts with primary series')
            cards.append(series)
    ids = [c['case_id'] for c in cards]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate validation case identifiers')
    return cards


def domain(case):
    """Only non-answer protocol fields may cross into a replay plan."""
    return {k: case[k] for k in ('case_id', 'title', 'metadata', 'system_size', 'axis', 'issues', 'metrics')} | {
        'points': [{k: v for k, v in p.items() if k in ('x', 'amplitude_scale', 'variance_scale')}
                   for p in case['points']]}
