"""Optional: regenerate public, minimized map data from the pinned Openpipe release + DOL/Census."""
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import ZipFile
import csv
import hashlib
import io
import json
import re
import subprocess

import duckdb
import shapefile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'data'
DOL = 'https://www.askebsa.dol.gov/FOIA%20Files/2024/Latest/'
INPUTS = {
    'dol-5500.zip': DOL+'F_5500_2024_Latest.zip',
    'dol-SCH_H.zip': DOL+'F_SCH_H_2024_Latest.zip',
    'dol-SCH_I.zip': DOL+'F_SCH_I_2024_Latest.zip',
    'zcta.zip': 'https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip',
    'states.zip': 'https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_state_20m.zip',
}


def records(name, suffix='.csv', delimiter=','):
    with ZipFile(CACHE/name) as z:
        member, = (m for m in z.namelist() if m.lower().endswith(suffix))
        with io.TextIOWrapper(z.open(member), encoding='latin-1' if suffix == '.csv' else 'utf-8') as stream:
            reader = csv.DictReader(stream, delimiter=delimiter)
            reader.fieldnames = [k.strip() for k in reader.fieldnames]
            yield from reader


def label(s):
    return ' '.join(s.upper().split())


def asset_band(value):
    try:
        a = Decimal(value)
        if a.is_finite() and a >= 0:
            return 1 if a == 0 else 2 if a < 100_000 else 3 if a < 1_000_000 else 4 if a < 10_000_000 else 5 if a < 100_000_000 else 6
    except InvalidOperation:
        pass
    return 0


def make():
    CACHE.mkdir(exist_ok=True)
    inputs = {}
    for name, url in INPUTS.items():
        file = CACHE/name
        if not file.exists():
            body = subprocess.check_output(['curl','-fsSL','--retry','2','--max-time','120',url])
            file.write_bytes(body)
        inputs[name] = {'url': url, 'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}

    db = duckdb.connect()
    db.read_parquet(str(CACHE/'employer_health_plans.parquet')).create_view('plans')
    db.read_parquet(str(CACHE/'benefit_advisers.parquet')).create_view('advisers')
    plans = db.execute('SELECT filing_id,state,insurance,trust,general_assets FROM plans ORDER BY filing_id').fetchall()
    labels = defaultdict(set)
    for fid, s in db.execute("SELECT DISTINCT filing_id,adviser FROM advisers WHERE role='insurance_broker' AND adviser IS NOT NULL").fetchall():
        s = label(s)
        if s and '@' not in s and not re.search(r'\b\d{3}[-. ]\d{3}[-. ]\d{4}\b|https?://',s):
            labels[fid].add(s)
    ids = {r[0] for r in plans}
    geo = {}
    for row in records('dol-5500.zip'):
        fid = row['ACK_ID'].strip()
        if fid in ids:
            assert fid not in geo
            geo[fid] = tuple(row[key].strip() for key in ('SPONS_DFE_MAIL_US_STATE','SPONS_DFE_MAIL_US_CITY','SPONS_DFE_MAIL_US_ZIP'))
    amounts = {}
    for name,key in [('dol-SCH_H.zip','TOT_ASSETS_EOY_AMT'),('dol-SCH_I.zip','SMALL_TOT_ASSETS_EOY_AMT')]:
        for row in records(name):
            fid = row['ACK_ID'].strip()
            if fid not in ids:
                continue
            band = asset_band(row[key].strip())
            if band:
                if fid in amounts and amounts[fid] != band:
                    amounts[fid] = 0  # conflicting financial schedules: no defensible size band
                else:
                    amounts[fid] = band

    points = {r['GEOID']: (round(float(r['INTPTLONG']),2),round(float(r['INTPTLAT']),2))
              for r in records('zcta.zip','.txt','\t')}
    city_zips = defaultdict(Counter)
    rows = []
    for fid, state, insurance, trust, general in plans:
        state = state or ''
        city = ''
        if fid in geo:
            raw_state, raw_city, raw_zip = geo[fid]
            if raw_state == state and state and raw_city:
                city = label(raw_city)
                zip5 = raw_zip[:5]
                if zip5 in points:
                    city_zips[(state,city)][zip5] += 1
        mask = int(bool(insurance)) | (int(bool(trust))<<1) | (int(bool(general))<<2)
        rows.append(((state, city),mask,amounts.get(fid,0),tuple(sorted(labels[fid]))))

    cities = sorted({r[0] for r in rows})
    city_id = {c:i for i,c in enumerate(cities)}
    city_data = []
    for c in cities:
        freq = city_zips[c]
        pos = points[min(freq, key=lambda z:(-freq[z],z))] if freq else (None,None)
        city_data.append([*c,*pos])
    brokers = sorted({b for r in rows for b in r[3]})
    broker_id = {b:i for i,b in enumerate(brokers)}
    counts = Counter((city_id[c],mask,band,tuple(broker_id[b] for b in bs)) for c,mask,band,bs in rows)
    combined = [[c,mask,band,count,*bs] for (c,mask,band,bs),count in sorted(counts.items())]
    outlines = {}
    names = {}
    with shapefile.Reader(str(CACHE/'states.zip')) as shp:
        for entry in shp.iterShapeRecords():
            state = entry.record['STUSPS']
            names[state] = entry.record['NAME']
            shape = entry.shape
            rings = []
            for begin,end in zip(shape.parts,[*shape.parts[1:],len(shape.points)]):
                ring = [[round(x-360 if state=='AK' and x>0 else x,3),round(y,3)] for x,y in shape.points[begin:end]]
                if len(ring)>=4:
                    rings.append(ring)
            outlines[state] = rings
    names.update(GU='Guam',VI='U.S. Virgin Islands')
    observed=Counter((cities[c][0],mask,band) for c,mask,band,*_ in combined)
    matched=sum(r[3] for r in combined if city_data[r[0]][1])
    mappable=sum(r[3] for r in combined if city_data[r[0]][2] is not None)
    assert sum(r[3] for r in combined)==len(plans)==66245
    assert matched>60_000 and mappable>55_000 and len(names)==54
    result = {'names':names,'cities':city_data,'brokers':brokers,'groups':combined,'outlines':outlines,
              'coverage':{'filings':len(plans),'city':matched,'located':mappable,'assets':sum(r[3] for r in combined if r[2]),
                          'trustAssets':sum(r[3] for r in combined if r[2] and r[1]&2), 'matchedDol':len(geo)},'inputs':inputs}
    (ROOT/'map-data.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    print(result['coverage'],len(cities),'city/state combinations,',len(brokers),'broker labels',len(observed),'state/type/size combinations')


if __name__=='__main__':
    make()
