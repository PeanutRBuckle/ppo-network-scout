from pathlib import Path
import json, html, re
import duckdb
from fetch import TABLES

ROOT=Path(__file__).parent
con=duckdb.connect()
for table in TABLES:
    p=ROOT/'data'/f'{table}.parquet'
    if not p.is_file():
        raise SystemExit(f'Missing {p.relative_to(ROOT)}. Run python fetch.py first.')
    con.read_parquet(str(p)).create_view(table)

def query(sql, args=()):
    cur=con.execute(sql,args)
    cols=[c[0] for c in cur.description]
    return [dict(zip(cols,r)) for r in cur.fetchall()]

def one(sql): return next(iter(query(sql)[0].values()))
for table,keys in [('employer_health_plans','filing_id'),('hospitals','ccn'),('hospital_systems','ccn'),('hospital_service_area','ccn,zip5')]:
    assert one(f'SELECT count(*) FROM (SELECT {keys} FROM {table} GROUP BY {keys} HAVING count(*)>1)')==0
assert one('SELECT count(DISTINCT ccn) FROM hospital_rates')==7
plans="benefit_arrangement IN ('mixed','trust_or_general_assets')"
market={}
map_data=json.loads((ROOT/'map-data.json').read_text(encoding='utf-8'))
for (state,) in con.execute('SELECT DISTINCT state FROM employer_health_plans WHERE state IS NOT NULL ORDER BY state').fetchall():
    summary=query(f'''SELECT count(*) AS filings,count(DISTINCT sponsor_ein) AS sponsors,
    count(*) FILTER(WHERE {plans}) AS flagged, count(DISTINCT sponsor_ein) FILTER(WHERE {plans}) AS flagged_sponsors,
    count(*) FILTER(WHERE benefit_arrangement='mixed') AS mixed, count(*) FILTER(WHERE benefit_arrangement='trust_or_general_assets') AS trust,
    count(*) FILTER(WHERE benefit_arrangement='insured_only_reported') AS insured,
    count(*) FILTER(WHERE benefit_arrangement='unknown') AS unknown FROM employer_health_plans WHERE state=?''',[state])[0]
    assert summary['flagged']==summary['mixed']+summary['trust']
    assert summary['filings']==summary['flagged']+summary['insured']+summary['unknown']
    summary['advisers']=query(f'''SELECT coalesce(nullif(upper(trim(a.adviser)),''),'Unknown') adviser, count(DISTINCT p.filing_id) filings
    FROM employer_health_plans p JOIN benefit_advisers a USING(filing_id)
    WHERE p.state=? AND p.{plans} AND a.role='insurance_broker' AND nullif(trim(a.adviser),'') IS NOT NULL
    GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5''',[state])
    summary['ma']=query('''SELECT coalesce(nullif(trim(parent_organization),''),'Unknown parent') AS name, sum(enrollment)::BIGINT AS members
    FROM ma_enrollment_state WHERE state=? AND plan_category='MA' AND enrollment>0 GROUP BY 1 ORDER BY 2 DESC, 1''',[state])
    market[state]=summary
zips={}
for z in ('84121','84129','84123','84119','84106'):
    rows=query('''SELECT s.ccn, coalesce(h.name,h.dba,'Unmatched facility') AS name, h.city,
    t.system_id, t.system_name, s.discharges, s.zip_share FROM hospital_service_area s LEFT JOIN hospitals h USING(ccn)
    LEFT JOIN hospital_systems t USING(ccn) WHERE s.zip5=? AND s.year=2025 ORDER BY s.discharges DESC,s.ccn''',[z])
    assert abs(sum(r['zip_share'] for r in rows)-1)<.001
    zips[z]=rows
rates={}
for code in ('73721','70553','45378','27447'):
    rates[code]=query('''SELECT r.ccn, coalesce(h.name,h.dba,'Unmatched CCN '||r.ccn) AS name, r.payer, r.plan, r.negotiated_dollars AS rate
    FROM hospital_rates r LEFT JOIN hospitals h USING(ccn)
    WHERE r.billing_code=? AND upper(r.code_type)='HCPCS' AND r.setting='outpatient' AND r.billing_class='facility'
    AND nullif(trim(r.modifiers),'') IS NULL AND r.methodology='fee schedule' AND r.negotiated_dollars>0
    AND r.plan LIKE 'COMMERCIAL%' AND r.plan NOT LIKE '%EXCHANGE%' AND r.payer NOT LIKE '%TRICARE%'
    ORDER BY r.negotiated_dollars,r.payer,r.plan,r.ccn,r.rate_id''',[code])
    assert len(rates[code])>=5
m=json.loads((ROOT/'manifest.json').read_text())
core={f['table']:f['rows'] for f in m['files'] if f['file']==f['table']+'.parquet'}
assert len(core)==144 and len(m['files'])==150 and sum(core.values())==1087255241
registry={str(s['id']):s for s in json.loads((ROOT/'sources.json').read_text())['sources']}
text=(ROOT/'index.template').read_text(encoding='utf-8')
for token,name in {'CSS':'style.css','DASHBOARD':'dashboard.template','GUIDE':'data-guide.template','MAP':'employer-map.template','MAPCSS':'employer-map.css','MAPJS':'employer-map.js'}.items():
    text=text.replace(f'@@{token}@@',(ROOT/name).read_text(encoding='utf-8'))

def cite(match):
    n=match[1]
    assert n in registry, n
    return f'<a class="cite" href="#s{n}">[{n}]</a>'

text=re.sub(r'<script\b[^>]*>.*?</script>|\[(\d+)\]',lambda m: cite(m) if m[1] is not None else m[0],text,flags=re.S)
labels=['Openpipe Health','Dataset catalog','Table dictionary','Openpipe caveats','Bulk downloads','Pinned release manifest','CMS payer-side TiC in-network rate schema','CMS hospital price transparency','DOL Form 5500 datasets','DOL self-insured plans report','AHRQ MEPS Insurance Component','KFF 2026 employer benefits survey','AMA competition research','Utah data access and releases','Utah APCD scope','Utah self-funded opt-in rule','DOL Form 5500 datasets guide','Census ZCTA Gazetteer','Census cartographic boundaries']
assert len(labels)==len(registry)
text=text.replace('@@SOURCES@@','\n'.join(f'<li id="s{n}"><a href="{html.escape(s["url"],quote=True)}">{html.escape(labels[n-1])}</a></li>' for n,s in sorted((int(k),v) for k,v in registry.items())))
assert text.count('@@DATA@@')==text.count('@@MAPDATA@@')==1 and text.count('@@')==4

def inline_json(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<','\\u003c')

text=text.replace('@@DATA@@',inline_json(dict(market=market,zips=zips,rates=rates,names=map_data['names'])))
text=text.replace('@@MAPDATA@@',inline_json({k:v for k,v in map_data.items() if k!='inputs'}))
output=ROOT/'dist'/'index.html'
output.parent.mkdir(exist_ok=True)
output.write_text(text,encoding='utf-8')
print(f'Built {output.relative_to(ROOT)} from the pinned Openpipe release. Dashboard query results:')
print({s:(m['filings'],m['flagged'],sum(x['members'] for x in m['ma'])) for s,m in market.items()})
print({z:(len(rows),sum(r['discharges'] for r in rows),rows[0]['name'],rows[0]['zip_share']) for z,rows in zips.items()})
print({c:(len(r),len({x['ccn'] for x in r}),r[0]['rate'],r[-1]['rate']) for c,r in rates.items()})
