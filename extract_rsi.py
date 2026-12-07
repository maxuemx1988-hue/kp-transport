import re, json
js = open('rsi.js', encoding='utf-8').read()
def parse_obj(s, start):
    i=start; depth=0; in_str=False; esc=False
    while i<len(s):
        c=s[i]
        if in_str:
            if esc: esc=False
            elif c=='\\': esc=True
            elif c=='"': in_str=False
        else:
            if c=='"': in_str=True
            elif c=='{': depth+=1
            elif c=='}':
                depth-=1
                if depth==0: return s[start:i+1]
        i+=1
    return None
pat=re.compile(r'\{id:"(\d{4}\.\d{4,5})",nickname:')
papers={}
for m in pat.finditer(js):
    obj=parse_obj(js,m.start())
    if not obj or 'title:' not in obj: continue
    def g(key):
        mm=re.search(r'\b'+key+r':"((?:[^"\\]|\\.)*)"',obj,re.S)
        return mm.group(1) if mm else None
    def arr(key):
        mm=re.search(r'\b'+key+r':\[(.*?)\]',obj,re.S)
        return re.findall(r'"((?:[^"\\]|\\.)*)"',mm.group(1)) if mm else []
    def n(key):
        mm=re.search(r'\b'+key+r':(\d+)',obj)
        return int(mm.group(1)) if mm else None
    pid=m.group(1)
    d=dict(pid=pid,nick=g('nickname'),title=g('title'),year=n('year'),
           published=g('published'),venue=g('venue'),status=g('status'),
           summary=g('summary') or g('abstract'),summaryZh=g('summaryZh'),tags=arr('tags'))
    if pid not in papers or (d['summary'] and len(d['summary'] or '')>len(papers[pid]['summary'] or '')):
        papers[pid]=d
dpat=re.compile(r'"(\d{4}\.\d{4,5})":\{([^{}]*)\}')
dims={}
for m in dpat.finditer(js):
    body=m.group(2); d={}
    for kv in re.finditer(r'(\w+):\[(.*?)\]', body):
        d[kv.group(1)]=re.findall(r'"((?:[^"\\]|\\.)*)"', kv.group(2))
    dims[m.group(1)]=d
json.dump({"papers":papers,"dims":dims}, open('rsi_data.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
nz=sum(1 for v in papers.values() if not v['summary'])
print('papers',len(papers),'no-summary',nz,'dims',len(dims))
print('ids only in dims:',list(set(dims)-set(papers))[:10])
