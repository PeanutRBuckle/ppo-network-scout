import concurrent.futures, hashlib, json, pathlib, subprocess, sys
import duckdb
root = pathlib.Path(__file__).parent
manifest = json.loads((root/'manifest.json').read_text())
base = 'https://data.openpipe.health/releases/'+manifest['data_version']+'/'
files = {x['file']: x for x in manifest['files']}
def fetch(name):
    f = name+'.parquet'; path = root/'data'/f; d = files[f]
    if not path.exists():
        blob = subprocess.check_output(['curl','-fsSL','--retry','2','--max-time','75',base+f])
        assert len(blob) == d['bytes'] and hashlib.sha256(blob).hexdigest() == d['sha256'], f
        path.write_bytes(blob)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == d['sha256'], f
    with duckdb.connect() as con:
        assert con.read_parquet(str(path)).count('*').fetchone()[0] == d['rows'], f
    return name, d['rows']
TABLES = ('hospital_rates', 'employer_health_plans', 'benefit_advisers',
          'hospital_service_area', 'hospitals', 'hospital_systems', 'ma_enrollment_state')

if __name__ == '__main__':
    (root/'data').mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(fetch,sys.argv[1:] or TABLES):
            print(result[0], result[1], 'rows verified')
