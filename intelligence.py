"""Conservative local evidence processing. No external model required."""
import re
from dataclasses import dataclass
from decimal import Decimal
from collections import Counter
import pymupdf
from engine import Chunk, Hit, tokenize

YEAR = re.compile(r'(?:19|20)\d{2}')
NUM = re.compile(r'\(?[+-]?\d[\d,]*(?:\.\d+)?\)?%?')
ALIASES = {'revenue':'net sales','revnue':'net sales','munafa':'net income','mulazim':'employees','idaray':'company','kitne':'how many','kitna':'how much','every month':'monthly subscription','monthly payment':'monthly subscription','subscripton':'subscription','headcount':'employees','staff':'employees'}

def normalize(q):
    q=q.casefold()
    for a,b in ALIASES.items(): q=re.sub(r'\b'+re.escape(a)+r'\b',b,q)
    return q

@dataclass(frozen=True)
class Row:
    document:str
    page:int
    label:str
    values:dict
    unit:str
    context:str
    def evidence(self):
        txt=f'{self.context}\n{self.label}: '+ ' | '.join(f'{y}: {v}' for y,v in self.values.items())+f' ({self.unit})'
        return Hit(Chunk(self.document,self.page,txt,f'{self.document}:{self.page}:{self.label}:{self.context}'),1)


def extract_rows(name,data):
    rows=[]
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        for pno,p in enumerate(doc,1):
            words=sorted(p.get_text('words'),key=lambda w:( (w[1]+w[3])/2,w[0]))
            lines=[]
            for w in words:
                y=(w[1]+w[3])/2
                if not lines or abs(y-lines[-1][0])>2.7: lines.append((y,[w]))
                else: lines[-1][1].append(w)
            years=[]; context=''; section=''; change=False
            full=p.get_text().lower()
            unit='dollars millions' if re.search(r'\bin millions\b',full) and '$' in full else 'as reported'
            for _,ws in lines:
                ws.sort(key=lambda w:w[0]); ts=[w[4] for w in ws]; txt=' '.join(ts)
                if len(ts)<=14 and len([t for t in ts if YEAR.fullmatch(t)])>=2 and all(YEAR.fullmatch(t) or t.lower()=='change' for t in ts):
                    years=[int(t) for t in ts if YEAR.fullmatch(t)]; change='change' in txt.lower(); section=''; continue
                if not years:
                    if len(ts)<=10 and re.search(r'performance|statements|balance sheets|gross margin|operating expenses',txt,re.I): context=txt
                    continue
                # Values occupy a separate right-side area. Reject prose and incomplete rows.
                first=next((i for i,w in enumerate(ws) if w[0]>p.rect.width*.35 and (NUM.fullmatch(w[4]) or w[4] in {'$','—','–'})),None)
                if first is None:
                    if len(ts)<=8 and txt.endswith(':'): section=txt.rstrip(':')
                    continue
                label=' '.join(ts[:first]).strip(); tail=' '.join(ts[first:])
                if not label or len(label)>110 or not re.search('[A-Za-z]',label): continue
                if not re.fullmatch(r'[\d\s,$.%()—–+\-]+',tail): continue
                vals=re.findall(r'\(?[+-]?\d[\d,]*(?:\.\d+)?\)?\s*%?|[—–]',tail)
                vals=[v.strip() for v in vals]
                if change and len(vals)==2*len(years)-1: vals=vals[::2]
                if len(vals)!=len(years): continue
                rowunit='percent' if all('%' in v for v in vals) else unit
                if 'per share' in label.lower() or section.lower()=='earnings per share': rowunit='USD per share'
                if section.lower().startswith('shares used'): rowunit='shares in thousands'
                rows.append(Row(name,pno,label,dict(zip(years,vals)),rowunit,' / '.join(filter(None,[context,section]))))
    return rows


def number(v):
    v=v.strip().replace(',','').replace('%','')
    if v.startswith('(') and v.endswith(')'): v='-'+v[1:-1]
    return Decimal(v)


def display(v,unit):
    if unit=='dollars millions': return f'${number(v)/1000:,.3f} billion ({number(v):,} million dollars)'
    return f'{v} ({unit})' if unit!='percent' else v


def choose(rows, label, year=None):
    exact=[r for r in rows if re.sub(r'\s*\(\d+\)$','',r.label.casefold())==label]
    if year is not None: exact=[r for r in exact if year in r.values]
    if not exact: return None
    # Avoid silently choosing conflicting values from different documents.
    if year is not None and len({(r.values[year],r.unit) for r in exact})>1: return None
    return sorted(exact,key=lambda r:('consolidated statements of operations' not in r.context.lower(),r.page))[0]


def _legacy_answer(question,idx,rows,k=4,semantic=None):
    q=normalize(question); years=[int(x) for x in YEAR.findall(q)]; hits=idx.search(q,k)
    if semantic:
        # reciprocal rank fusion, not a guarantee of semantic relevance
        sh=semantic.search(q,k); combined={}
        for ranklist in (hits,sh):
            for i,h in enumerate(ranklist):
                old=combined.get(h.chunk.key,(h.chunk,0)); combined[h.chunk.key]=(h.chunk,old[1]+1/(60+i+1))
        hits=sorted([Hit(c,s) for c,s in combined.values()],key=lambda h:-h.score)[:k]
    # Financial rows: strict year binding. No extrapolation from other years.
    labels={'total net sales':'total net sales','net sales':'total net sales','net income':'net income','total assets':'total assets','total liabilities':'total liabilities','research and development':'research and development','r&d':'research and development','operating income':'operating income','total current assets':'total current assets','total current liabilities':'total current liabilities','cash and cash equivalents':'cash and cash equivalents'}
    metric=next((v for a,v in labels.items() if a in q),None)
    y=years[-1] if years else None
    if 'net profit margin' in q or 'current ratio' in q:
        pair=('net income','total net sales') if 'margin' in q else ('total current assets','total current liabilities')
        if y is not None and len({c.key.split(':')[0] for c in idx.chunks})==1:
            a,b=[choose(rows,l,y) for l in pair]
            if a and b and a.unit==b.unit:
                try:
                    x,z=number(a.values[y]),number(b.values[y]); rate=x/z
                    fmt=f'{rate*100:.2f}%' if 'margin' in q else f'{rate:.2f}'
                    return f'{y}: {fmt}\nCalculation: {x:,} ÷ {z:,}'+(' × 100' if 'margin' in q else '')+' [1][2]',[a.evidence(),b.evidence()],'Calculated from extracted table rows'
                except ArithmeticError: pass
    # Only direct financial metric requests; do not confuse product or region sales with company totals.
    simple=metric and not re.search(r'iphone|ipad|\bmac\b|services|segment|region|china|europe|americas|japan|why|risk|highest|lowest|margin|ratio|percentage|percent|share of|proportion',q)
    if simple and y is not None and len({c.key.split(':')[0] for c in idx.chunks})==1:
        matches=[r for r in rows if r.label.casefold()==metric]
        if matches and not any(y in r.values for r in matches): return f'No extracted table provides {metric} for {y}. The requested year is not supported by the indexed evidence.',[],'Requested period unavailable in extracted tables'
        r=choose(rows,metric,y)
        if r:
            try:
                if re.search(r'increase|decrease|change|compared|difference',q) and len(set(years))<=2:
                    before,after=sorted(set(years)) if len(set(years))==2 else (y-1,y)
                    if len(set(years))==1 and re.search(r'compared (?:with|to) '+str(y),q):
                        before,after=y,max(r.values)
                    if before==after: return 'Specify the two fiscal years you want to compare.',[],'Clarification required' 
                    if before in r.values and after in r.values:
                        delta=number(r.values[after])-number(r.values[before]); sign='increased' if delta>0 else 'decreased' if delta<0 else 'did not change'
                        return f'{metric.capitalize()} {sign} by {display(str(abs(delta)),r.unit)} from {before} to {after}. [1]',[r.evidence()],'Calculated from extracted table rows'
                if re.search(r'correct\?|right\?',q): return f'The reported {metric} for {y} was {display(r.values[y],r.unit)}. [1]',[r.evidence()],'Reported table value'
                return f'{metric.capitalize()} for {y}: {display(r.values[y],r.unit)}. [1]',[r.evidence()],'Reported table value'
            except (ArithmeticError,ValueError): pass
    # Product/category and segment values are only selected from explicit, compatible table contexts.
    if y is not None and len({c.key.split(':')[0] for c in idx.chunks})==1 and re.search(r'net sales|sales|net income',q):
        groups=[r for r in rows if y in r.values and r.unit=='dollars millions' and 'segment operating performance' in r.context.lower() and not r.label.lower().startswith('total')]
        if re.search(r'highest|largest|most',q) and re.search(r'geograph|segment|region',q) and len(groups)>=2:
            try:
                r=max(groups,key=lambda r:number(r.values[y])); return f'{r.label}: {display(r.values[y],r.unit)} in {y}. [1]',[r.evidence()]+[x.evidence() for x in groups if x!=r],'Compared extracted segment rows'
            except (ValueError,ArithmeticError): pass
        products=[r for r in rows if y in r.values and 'products and services performance' in r.context.lower() and not r.label.lower().startswith('total') and re.search(r'\b'+re.escape(re.sub(r'\s*\(\d+\)$','',r.label.lower()))+r'\b',q)]
        if len(products)==1 and not re.search(r'growth|change|increase|decrease|margin|compare|why|percentage|percent|share of|proportion',q):
            r=products[0]; return f'{r.label} net sales in {y}: {display(r.values[y],r.unit)}. [1]',[r.evidence()],'Reported category table value'
    # Direct fact about employees: select a sentence with an explicit count, not arbitrary numbers.
    if len({c.key.split(':')[0] for c in idx.chunks})==1 and 'employees' in q and re.search(r'how many|number|count',q):
        for h in hits:
            m=re.search(r'[^.!?]*\b\d[\d,]*\s+(?:full-time equivalent\s+)?employees\b[^.!?]*',h.chunk.text,re.I)
            if m and (not years or str(y) in m.group()): return m.group().strip()+'. [1]',[h],'Extracted evidence sentence'
    # General recurring-price + one-time fee arithmetic, only when explicitly present in one passage.
    if len({c.key.split(':')[0] for c in idx.chunks})==1 and re.search(r'\b(monthly|month|months)\b',q) and re.search(r'pay|cost|fee|subscription',q):
        for h in hits:
            t=h.chunk.text
            monthly=re.search(r'monthly (?:subscription|fee|payment) (?:costs?|is|of)\s+([A-Z]{3}|[$€£])\s*([\d,]+(?:\.\d+)?)',t,re.I)
            setup=re.search(r'(?:one-time )?setup fee (?:costs?|is|of)\s+([A-Z]{3}|[$€£])\s*([\d,]+(?:\.\d+)?)',t,re.I)
            if monthly:
                currency=monthly[1].upper(); amount=number(monthly[2]);
                if re.search(r'includ|total',q) and 'setup' in q and setup and setup[1].upper()==currency:
                    n=re.search(r'\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|first) months?\b',q)
                    if n:
                        count=int(n[1]) if n[1].isdigit() else {'one':1,'first':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'twelve':12}[n[1]]
                        fee=number(setup[2]); return f'{currency} {amount*count+fee:,} (before any discounts or other fees). Calculation: {amount:,} × {count} + {fee:,}. [1]',[h],'Calculated from explicit recurring and setup fees'
                if not re.search(r'total|setup|months|discount|trial',q): return f'Monthly subscription: {currency} {amount:,}. [1]',[h],'Extracted recurring price'
    # Safe fallback: show short candidate evidence, not fabricated answers.
    if not hits: return 'No relevant evidence retrieved. This does not prove the answer is absent.',[],'Insufficient retrieved evidence'
    terms=set(tokenize(q)); stop={'company','apple','report','annual','total','actual','fiscal','year','name'}; meaningful=terms-stop-set(map(str,years))
    selected=[]; excerpts=[]
    for h in hits:
        sentences=re.split(r'(?<=[.!?])\s+(?=[A-Z])',h.chunk.text)
        s=max(sentences,key=lambda t:len(meaningful & set(tokenize(t))))
        if meaningful and not meaningful & set(tokenize(s)): continue
        if years and not all(str(year) in h.chunk.text for year in years): continue
        if s in excerpts: continue
        excerpts.append(s); selected.append(h)
    if not selected: return 'No sufficiently matching evidence retrieved for this question. Try rephrasing or enabling optional hybrid search.',[],'Insufficient retrieved evidence'
    return 'Candidate evidence (not a verified answer):\n\n'+'\n\n'.join(f'[{i}] {s[:650]}'+('…' if len(s)>650 else '') for i,s in enumerate(excerpts,1)),selected,'Evidence preview · no generated answer'

# v0.3: Explicit, conservative query routing. All figures come from extracted rows.
METRICS = {'total net sales':'total net sales', 'net sales':'total net sales',
           'net income':'net income', 'total assets':'total assets',
           'total liabilities':'total liabilities', 'total current assets':'total current assets',
           'total current liabilities':'total current liabilities', 'operating income':'operating income',
           'research and development':'research and development', 'r&d':'research and development',
           'total operating expenses':'total operating expenses', 'total cost of sales':'total cost of sales'}

def row_name(r):
    return re.sub(r'\s*\(\d+\)$','',r.label.casefold())

def category_rows(rows,q):
    candidates=[r for r in rows if any(c in r.context.casefold() for c in ('products and services performance','segment operating performance')) and not row_name(r).startswith('total') and re.search(r'\b'+re.escape(row_name(r))+r'\b',q)]
    # Prefer longest matching phrase, but do not silently select among distinct categories.
    names={row_name(r) for r in candidates}
    names={n for n in names if not any(n!=other and re.search(r'\b'+re.escape(n)+r'\b',other) for other in names)}
    return [r for r in candidates if row_name(r) in names]

def metric_rows(rows,q):
    cats=category_rows(rows,q)
    if cats and re.search(r'\b(sales|income)\b',q): return cats
    names={v for a,v in METRICS.items() if re.search(r'\b'+re.escape(a)+r'\b',q)}
    if len(names)!=1: return []
    return [r for r in rows if row_name(r) in names]

def consistent_row(candidates,years):
    """Require one comparable row covering all requested periods, with no conflicting observations."""
    if not candidates or len({row_name(r) for r in candidates})!=1: return None
    complete=[r for r in candidates if all(y in r.values for y in years)]
    if not complete: return None
    r=sorted(complete,key=lambda x:('consolidated statements of operations' not in x.context.casefold(),x.page))[0]
    try:
        for y in years:
            if len({(number(c.values[y]),c.unit) for c in candidates if y in c.values})!=1: return None
            number(r.values[y])
    except (ArithmeticError,ValueError): return None
    return r

def page_passages(idx):
    """Reassemble overlapping word windows in page order, without crossing page boundaries."""
    pages={}
    for c in idx.chunks:
        key=(c.document,c.page,c.key.rsplit(':',2)[0]); pages.setdefault(key,[]).append(c)
    for (doc,page,digest),chunks in pages.items():
        try: chunks.sort(key=lambda c:int(c.key.rsplit(':',1)[1]))
        except ValueError: pass
        words=[]
        for c in chunks:
            w=c.text.split()
            try: start=int(c.key.rsplit(':',1)[1]); overlap=max(0,len(words)-start)
            except ValueError: overlap=0
            words.extend(w[overlap:])
        yield doc,page,digest,' '.join(words)

def causal_answer(q,idx,rows,year):
    cats=category_rows(rows,q)
    names={row_name(r) for r in cats}
    if len(names)!=1 or year is None or not re.search(r'\b(sales|income)\b',q): return None
    name=next(iter(names)); direction='decreased' if re.search(r'decreas|declin|fall|fell|drop',q) else 'increased' if re.search(r'increas|grew|grow|rise|rose',q) else None
    candidates=[]
    for doc,page,digest,t in page_passages(idx):
        # Anchor the explanation to category, metric, period and causal language in a complete sentence.
        pattern=r'\b'+re.escape(name)+r'\s+net sales\s+(?:increased|decreased|were relatively flat)\b[^.!?]*?\b'+str(year)+r'\b[^.!?]*?\b(?:due (?:primarily )?to|because of|driven (?:primarily )?by)\b[^.!?]+[.!?]'
        for m in re.finditer(pattern,t,re.I):
            sentence=m.group().strip()
            if direction and not re.search(r'\b'+direction+r'\b',sentence,re.I): continue
            if YEAR.findall(sentence)[0]!=str(year): continue
            # A second sentence is included only if it explicitly refers to the same subject and year.
            tail=t[m.end():]
            extra=re.match(r'\s*((?:The weakness|The strength|Currency fluctuations|Exchange rate fluctuations)[^.?!]*(?:(?<=U)\.S\.[^.?!]*)?[^.?!]*\.)',tail,re.I)
            if extra and name in extra[1].casefold() and str(year) in extra[1]: sentence+=' '+extra[1].strip()
            candidates.append((sentence,Hit(Chunk(doc,page,sentence,f'{digest}:{page}:causal:{m.start()}'),1.0)))
    if len({t for t,h in candidates})==1 and candidates:
        sentence,h=candidates[0]; return sentence+' [1]',[h],'Extracted causal evidence · report wording'
    return None

def answer(question,idx,rows,k=4,semantic=None):
    q=normalize(question); years=sorted(set(int(x) for x in YEAR.findall(q)))
    single=len({c.key.split(':')[0] for c in idx.chunks})==1
    if single:
        # Multi-year lookup: never report only the final year as a comparison.
        if len(years)>=2 and re.search(r'compare|comparison|trend|historical|by year|each year|\band\b',q) and not re.search(r'why|margin|ratio|percent|percentage|share of|proportion|increase|decrease|difference|growth|change|highest|lowest',q):
            candidates=metric_rows(rows,q); r=consistent_row(candidates,years)
            if r:
                lines=[f'{y}: {display(r.values[y],r.unit)}' for y in years]
                return r.label+' — historical comparison [1]\n'+'\n'.join(lines),[r.evidence()],'Multi-year table comparison'
            return 'A complete, consistent extracted row for all requested years was not found. No partial comparison is presented as complete.',[],'Comparison evidence incomplete'
        # Percentage contribution: category divided by the matching total from the same document/table context.
        if re.search(r'percentage|percent|share of|proportion|contribution',q) and re.search(r'\b(total net sales|total sales)\b',q) and not re.search(r'growth|change|increase|decrease|margin',q):
            if len(years)==1:
                y=years[0]; r=consistent_row(category_rows(rows,q),years)
                if r:
                    totals=[t for t in rows if row_name(t)=='total net sales' and t.document==r.document and t.context==r.context and t.page==r.page and t.unit==r.unit]
                    total=consistent_row(totals,years)
                    if total and r.unit!='percent':
                        try:
                            a,b=number(r.values[y]),number(total.values[y])
                            if b>0 and 0<=a<=b:
                                return f'{r.label} share of total net sales in {y}: {a/b*100:.2f}%\nCalculation: {a:,} ÷ {b:,} × 100 [1][2]',[r.evidence(),total.evidence()],'Calculated category share'
                        except ArithmeticError: pass
            return 'Could not establish a compatible category and total for the requested period. No percentage calculated.',[],'Calculation evidence incomplete'
        if re.search(r'\bwhy\b|reason for',q) and len(years)==1:
            result=causal_answer(q,idx,rows,years[0])
            if result: return result
    if single and len(years)>1 and not re.search(r'increase|decrease|difference|growth|change|compared',q):
        return 'This multi-period question is not supported by the deterministic comparison engine. Try one metric and explicit years.',[],'Comparison evidence incomplete'
    return _legacy_answer(question,idx,rows,k,semantic)

def chart_data(label,hits,question):
    """Only chart actual deterministic results, not arbitrary retrieved text."""
    if label!='Multi-year table comparison' or len(hits)!=1: return None
    t=hits[0].chunk.text
    # Evidence includes all periods from the row; caller filters to the requested years.
    pairs=re.findall(r'\b((?:19|20)\d{2}):\s*(\(?[+-]?\d[\d,]*(?:\.\d+)?\)?%?)',t)
    try:
        requested=set(map(int,YEAR.findall(question)))
        unit='USD billions' if t.endswith('(dollars millions)') else 'as reported'
        values={int(y):float(number(v)/(1000 if unit=='USD billions' else 1)) for y,v in pairs if int(y) in requested}
        if set(values)!=requested or len(values)<2: return None
        return {'unit':unit,'values':values}
    except (ArithmeticError,ValueError): return None
