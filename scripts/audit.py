
import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, datetime
from calendar import monthrange
from decimal import Decimal, InvalidOperation
from bisect import bisect_left, bisect_right
from scripts import config as c

AUDIT_DIR = getattr(c, 'AUDIT_DIR', c.DATA_DIR / 'audit')
INDICATORS = {
    'NUMBER_OF_SHARES': (c.NUMBER_OF_SHARES_DIR, ['OUTSTANDING_SHARES']),
    'NET_REVENUE': (c.NET_REVENUE_DIR, ['NET_REVENUE_ACCUMULATED']),
    'EPS': (c.EARNINGS_PER_SHARE_DIR, ['EPS_COMMON_ACCUMULATED', 'EPS_PREFERRED_ACCUMULATED', 'EPS_GENERAL_ACCUMULATED']),
    'BVPS': (c.BOOK_VALUE_PER_SHARE_DIR, ['BOOK_VALUE_PER_SHARE']),
    'FCFPS': (c.FREE_CASH_FLOW_PER_SHARE_DIR, ['FCF_PER_SHARE_ACCUMULATED']),
}
PENDING = {'NOT_DOWNLOADED', 'NOT_PROCESSED'}

def read_csv(path, required=()):
    if not path.exists():
        return []
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        missing = set(required) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Colunas ausentes em {path}: {sorted(missing)}")
        return list(reader)

def write_csv(path, rows, fields=()):
    fields = list(dict.fromkeys([*fields, *(k for r in rows for k in r)]))
    tmp = path.with_suffix('.csv.part')
    with tmp.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)

def number(value):
    try:
        n = Decimal(str(value))
        return n if n.is_finite() else None
    except (InvalidOperation, ValueError):
        return None

def iso(value):
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return ''

def pct(a, b):
    return round(100*a/b, 2) if b else None

def key(r):
    day = iso(r['DATE'])
    kind = r['TYPE'].strip().upper()
    if not day or kind not in {'ITR', 'DFP'}:
        raise ValueError(f'Chave de documento inválida: {r}')
    return int(r['CD_CVM']), day, kind

def unique(rows):
    out = {}
    for r in rows:
        k = key(r)
        if k in out:
            raise ValueError(f'Registro duplicado: {k}')
        out[k] = r
    return out

def interval(dates):
    return min(dates, default=''), max(dates, default='')

def status(record, downloaded, fields):
    if record is None:
        return 'NOT_PROCESSED' if downloaded else 'NOT_DOWNLOADED'
    s = record.get('STATUS') or 'UNKNOWN'
    if s == 'SUCCESS' and not any(number(record.get(f)) is not None for f in fields):
        return 'VALUE_MISSING'
    return s

def audit_documents(index, processed):
    docs, issues = [], []
    for k, src in sorted(index.items()):
        code, day, kind = k
        path = c.CVM_DOCUMENTS_DIR / str(code) / f'{day}_{kind}.zip'
        try:
            size = path.stat().st_size
        except FileNotFoundError:
            size = 0
        r = {**src, 'CD_CVM': code, 'DATE': day, 'TYPE': kind, 'YEAR': int(day[:4]), 'DOWNLOADED': int(size > 0), 'SIZE_BYTES': size}
        states = []
        formats = set()
        for name, (_, fields) in INDICATORS.items():
            p = processed[name].get(k)
            s = status(p, size > 0, fields)
            if p and p.get('FORMAT'):
                formats.add(p['FORMAT'])
            if name == 'NUMBER_OF_SHARES' and s == 'SUCCESS' and number(p.get('OUTSTANDING_SHARES')) <= 0:
                s = 'INVALID_SHARE_COUNT'
            if p and not size:
                issues.append({'CD_CVM':code,'DATE':day,'TYPE':kind,'INDICATOR':name,'STATUS':'PROCESSED_WITHOUT_ZIP'})
            r[name+'_STATUS'] = s
            states.append(s)
            if s != 'SUCCESS' and s not in PENDING:
                issues.append({'CD_CVM':code,'DATE':day,'TYPE':kind,'INDICATOR':name,'STATUS':s,'ERROR':(p or {}).get('ERROR',''),'FORMAT':(p or {}).get('FORMAT','')})
        for cls in ('COMMON','PREFERRED','GENERAL'):
            r['EPS_'+cls+'_AVAILABLE'] = int(r['EPS_STATUS']=='SUCCESS' and number(processed['EPS'].get(k,{}).get('EPS_'+cls+'_ACCUMULATED')) is not None)
        r['FORMAT'] = '; '.join(sorted(formats))
        r['SUCCESS_COUNT'] = states.count('SUCCESS')
        r['PROCESSED_COUNT'] = sum(s not in PENDING for s in states)
        r['ERROR_COUNT'] = states.count('ERROR')
        r['DOCUMENT_STATUS'] = (('PROCESSED_WITHOUT_ZIP' if r['PROCESSED_COUNT'] else 'NOT_DOWNLOADED') if not size else 'NOT_PROCESSED' if not r['PROCESSED_COUNT'] else 'COMPLETE' if r['SUCCESS_COUNT']==5 else 'PROCESSING_PARTIAL' if r['PROCESSED_COUNT']<5 else 'PARTIAL' if r['SUCCESS_COUNT'] else 'NO_SUCCESS')
        docs.append(r)
    return docs, issues

def summarize(rows):
    n = len(rows)
    downloaded = sum(r['DOWNLOADED'] for r in rows)
    attempted = sum(r['PROCESSED_COUNT'] for r in rows)
    success = sum(r['SUCCESS_COUNT'] for r in rows)
    errors = sum(r['ERROR_COUNT'] for r in rows)
    first,last = interval([r['DATE'] for r in rows])
    return {'DOCUMENTS_EXPECTED':n,'DOCUMENTS_DOWNLOADED':downloaded,'DOCUMENTS_NOT_DOWNLOADED':n-downloaded,'DOCUMENTS_PROCESSED':sum(r['PROCESSED_COUNT']>0 for r in rows),'DOCUMENTS_FULLY_PROCESSED':sum(r['PROCESSED_COUNT']==5 for r in rows),'DOCUMENTS_COMPLETE':sum(r['DOCUMENT_STATUS']=='COMPLETE' for r in rows),'DOWNLOAD_COVERAGE_PCT':pct(downloaded,n),'EXTRACTIONS_EXPECTED':5*n,'EXTRACTIONS_ATTEMPTED':attempted,'EXTRACTIONS_SUCCESS':success,'EXTRACTIONS_ERRORS':errors,'EXTRACTIONS_OTHER_STATUS':attempted-success-errors,'EXTRACTION_SUCCESS_PCT':pct(success,attempted),'INDICATOR_COVERAGE_PCT':pct(success,5*n),'FIRST_EXPECTED_DATE':first,'LAST_EXPECTED_DATE':last,'SIZE_GB':round(sum(r['SIZE_BYTES'] for r in rows)/1e9,3)}

def indicator_summary(rows, name):
    counts = Counter(r[name+'_STATUS'] for r in rows)
    good = [r for r in rows if r[name+'_STATUS']=='SUCCESS']
    first,last = interval([r['DATE'] for r in good])
    attempted = sum(v for k,v in counts.items() if k not in PENDING)
    return {'INDICATOR':name,'EXPECTED':len(rows),'ATTEMPTED':attempted,'SUCCESS':len(good),'COVERAGE_PCT':pct(len(good),len(rows)),'SUCCESS_RATE_PCT':pct(len(good),attempted),'FIRST_AVAILABLE_DATE':first,'LAST_AVAILABLE_DATE':last,'ITR_AVAILABLE':sum(r['TYPE']=='ITR' for r in good),'DFP_AVAILABLE':sum(r['TYPE']=='DFP' for r in good),'STATUS_DETAILS':'; '.join(f'{k}: {v}' for k,v in sorted(counts.items()))}

def audit_price(ticker):
    path = c.PRICES_DIR / f'{ticker}.csv'
    rows = read_csv(path, ('Date', 'Close'))
    dates = Counter()
    valid = set()
    missing = invalid = nonpositive = bad_dates = 0
    for r in rows:
        day = iso(r.get('Date'))
        if not day:
            bad_dates += 1
        else:
            dates[day] += 1
        raw = r.get('Close')
        value = number(raw)
        if raw is None or str(raw).strip().lower() in ('','nan','none','null'):
            missing += 1
        elif value is None:
            invalid += 1
        elif value <= 0:
            nonpositive += 1
        elif day:
            valid.add(day)
    # Datas duplicadas são excluídas até revisão.
    valid = sorted(d for d in valid if dates[d]==1)
    first,last = interval(valid)
    duplicates = sum(n-1 for n in dates.values())
    s = 'FILE_NOT_FOUND' if not path.exists() else 'NO_VALID_PRICES' if not valid else 'REVIEW' if any((missing,invalid,nonpositive,bad_dates,duplicates)) else 'SUCCESS'
    return {'TICKER':ticker,'STATUS':s,'FIRST_PRICE_DATE':first,'LAST_PRICE_DATE':last,'TOTAL_OBSERVATIONS':len(rows),'VALID_OBSERVATIONS':len(valid),'MISSING_VALUES':missing,'INVALID_VALUES':invalid,'NON_POSITIVE_PRICES':nonpositive,'INVALID_DATES':bad_dates,'DUPLICATE_DATES':duplicates,'DATES_WITH_DUPLICATES':sum(n>1 for n in dates.values())}, valid

def quarter_start(day):
    d = date.fromisoformat(day)
    return date(d.year, 3*((d.month-1)//3)+1, 1).isoformat()

def audit_market(companies, grouped):
    prices, pairs, coverage, detail = [], [], [], []
    cache = {}
    for company in companies:
        code = int(company['CD_CVM'])
        name = company.get('Ação','')
        classes = {cls: sorted(set(t.strip().upper() for t in company.get(col,'').split(',') if t.strip())) for cls,col in [('COMMON','Ticker ON'),('PREFERRED','Ticker PN'),('UNIT','Ticker Unit')]}
        for cls,tickers in classes.items():
            for ticker in tickers:
                if ticker not in cache:
                    cache[ticker] = audit_price(ticker)
                stats, days = cache[ticker]
                prices.append({'CD_CVM':code,'COMPANY':name,'SHARE_TYPE':cls,**stats})
                for indicator in INDICATORS:
                    available, overlap, disclosed = set(), set(), set()
                    for r in grouped.get(code,[]):
                        fundamental_ok = r[indicator+'_STATUS']=='SUCCESS'
                        eps_basis = ''
                        if indicator=='EPS':
                            if cls!='UNIT' and r['EPS_'+cls+'_AVAILABLE']:
                                eps_basis = cls
                            elif r['EPS_GENERAL_AVAILABLE']:
                                eps_basis = 'GENERAL_ONLY'
                            else:
                                eps_basis = 'CLASS_NOT_AVAILABLE'
                        day = r['DATE']
                        start = quarter_start(day)
                        n = bisect_right(days,day)-bisect_left(days,start)
                        delivery = iso(r.get('DELIVERY_DATE'))
                        # Próximo pregão estritamente posterior à divulgação.
                        pos = bisect_right(days,delivery) if delivery else len(days)
                        next_day = days[pos] if pos<len(days) and days[0]<=delivery else ''
                        eligible = fundamental_ok and (indicator!='EPS' or eps_basis==cls)
                        if eligible:
                            available.add(day)
                            if n and days[0]<=day and days[-1]>=day:
                                overlap.add(day)
                            if next_day:
                                disclosed.add(day)
                        detail.append({'CD_CVM':code,'TICKER':ticker,'SHARE_TYPE':cls,'INDICATOR':indicator,'DATE':day,'TYPE':r['TYPE'],'DELIVERY_DATE':delivery,'FUNDAMENTAL_STATUS':r[indicator+'_STATUS'],'EPS_BASIS':eps_basis,'ELIGIBLE_CLASS':int(eligible),'PRICE_OBSERVATIONS_IN_QUARTER':n,'PRICE_RANGE_COVERS_REFERENCE':int(bool(days and days[0]<=day<=days[-1])),'FIRST_PRICE_AFTER_DELIVERY':next_day})
                    first,last = interval(overlap)
                    coverage.append({'CD_CVM':code,'COMPANY':name,'TICKER':ticker,'SHARE_TYPE':cls,'INDICATOR':indicator,'FIRST_PRICE_DATE':stats['FIRST_PRICE_DATE'],'LAST_PRICE_DATE':stats['LAST_PRICE_DATE'],'FUNDAMENTAL_DATES_EXPECTED':len({r['DATE'] for r in grouped.get(code,[])}),'FUNDAMENTAL_DATES_AVAILABLE':len(available),'FIRST_FUNDAMENTAL_DATE':min(available,default=''),'LAST_FUNDAMENTAL_DATE':max(available,default=''),'COMMON_COVERAGE_PCT':pct(len(overlap),len(available)),'COMMON_REFERENCE_DATES':len(overlap),'DATES_WITH_POST_DELIVERY_PRICE':len(disclosed),'FIRST_COMMON_DATE':first,'LAST_COMMON_DATE':last})
        for on in classes['COMMON']:
            for pn in classes['PREFERRED']:
                a,b = set(cache[on][1]),set(cache[pn][1])
                common = a & b
                first,last = interval(common)
                pairs.append({'CD_CVM':code,'COMPANY':name,'TICKER_ON':on,'TICKER_PN':pn,'ON_OBSERVATIONS':len(a),'PN_OBSERVATIONS':len(b),'COMMON_OBSERVATIONS':len(common),'FIRST_COMMON_DATE':first,'LAST_COMMON_DATE':last,'ON_ONLY_WITHIN_COMMON_RANGE':sum(first<=d<=last for d in a-b),'PN_ONLY_WITHIN_COMMON_RANGE':sum(first<=d<=last for d in b-a)})
    return prices,pairs,coverage,detail

def main(company_code=None):
    path = c.DOCUMENTS_INDEX_FILE
    if company_code is not None and not path.is_file():
        path = path.with_name(f'documents_index_{company_code}.csv')
    for required_path in (c.COMPANIES_FILE, path):
        if not required_path.is_file():
            raise FileNotFoundError(required_path)
    companies = [r for r in read_csv(c.COMPANIES_FILE, ('CD_CVM','Ticker ON','Ticker PN','Ticker Unit')) if r.get('CD_CVM','').strip() and (company_code is None or int(r['CD_CVM'])==company_code)]
    if not companies:
        raise ValueError('Nenhuma empresa selecionada')
    codes = {int(r['CD_CVM']) for r in companies}
    index = unique(r for r in read_csv(path, ('CD_CVM','DATE','TYPE')) if int(r['CD_CVM']) in codes)
    if not index:
        raise ValueError(f'Nenhum documento selecionado em {path}')
    print(f'Índice utilizado: {path} ({len(index)} documentos)')
    processed = {name:unique(r for code in codes for r in read_csv(directory/f'{code}.csv', ('CD_CVM','DATE','TYPE','STATUS'))) for name,(directory,_) in INDICATORS.items()}
    docs,issues = audit_documents(index,processed)
    for name, records in processed.items():
        for k in records.keys()-index.keys():
            issues.append({'CD_CVM':k[0],'DATE':k[1],'TYPE':k[2],'INDICATOR':name,'STATUS':'NOT_IN_INDEX'})
    grouped, years = defaultdict(list),defaultdict(list)
    for r in docs:
        grouped[int(r['CD_CVM'])].append(r)
        years[r['YEAR']].append(r)
    company_rows, indicators, gaps = [],[],[]
    names = {int(r['CD_CVM']): r.get('Ação','') for r in companies}
    for code in sorted(codes):
        rows = grouped[code]
        if not rows:
            issues.append({'CD_CVM':code,'STATUS':'COMPANY_WITHOUT_INDEX'})
            continue
        dates = {r['DATE'] for r in rows}
        first, last = interval(list(dates))
        for year in range(int(first[:4]), int(last[:4])+1):
            for month in (3,6,9,12):
                day = date(year,month,monthrange(year,month)[1]).isoformat()
                if first <= day <= last and day not in dates:
                    gaps.append({'CD_CVM':code,'COMPANY':names[code],'DATE':day,'STATUS':'CALENDAR_QUARTER_NOT_IN_INDEX'})
    for code in sorted(codes):
        rows = grouped[code]
        company_rows.append({'CD_CVM':code,'COMPANY':names[code],**summarize(rows)})
        indicators.extend({'CD_CVM':code,'COMPANY':names[code],**indicator_summary(rows,name)} for name in INDICATORS)
    annual = [{'YEAR':year,**summarize(rows),**{name+'_AVAILABLE':sum(r[name+'_STATUS']=='SUCCESS' for r in rows) for name in INDICATORS}} for year,rows in sorted(years.items())]
    prices,pairs,coverage,detail = audit_market(companies,grouped)
    summary = {'GENERATED_AT':datetime.now().isoformat(),'COMPANIES':len(codes),'INDEX_PATH':str(path),'COMPANIES_WITH_INDEX':sum(bool(grouped[code]) for code in codes),'CALENDAR_QUARTER_GAPS':len(gaps),**summarize(docs),'TICKERS':len({r['TICKER'] for r in prices}),'TICKERS_WITH_VALID_PRICES':len({r['TICKER'] for r in prices if r['VALID_OBSERVATIONS']}),'PAIRS_WITH_COMMON_PRICES':sum(r['COMMON_OBSERVATIONS']>0 for r in pairs)}
    out = AUDIT_DIR if company_code is None else AUDIT_DIR/str(company_code)
    out.mkdir(parents=True,exist_ok=True)
    tables = {'summary':[summary],'documents':docs,'companies':company_rows,'indicators':indicators,'annual_coverage':annual,'issues':issues,'prices':prices,'pairs_coverage':pairs,'cointegration_coverage':coverage,'cointegration_details':detail,'quarter_gaps':gaps}
    for name,rows in tables.items():
        write_csv(out/f'{name}.csv',rows,('CD_CVM','DATE','TYPE','INDICATOR','STATUS','ERROR') if name=='issues' else ('CD_CVM','COMPANY','DATE','STATUS') if name=='quarter_gaps' else ())
    lines = ['# Auditoria de disponibilidade','',*[f'- {k}: {v}' for k,v in summary.items()],'','## Cobertura por indicador','', '| Indicador | Disponíveis | Esperados | Cobertura (%) |','|---|---:|---:|---:|']
    for name in INDICATORS:
        r = indicator_summary(docs,name)
        lines.append(f"| {name} | {r['SUCCESS']} | {r['EXPECTED']} | {r['COVERAGE_PCT']} |")
    lines += ['', '## Preços e pares', '', '| Ticker | Observações válidas | Início | Fim | Status |','|---|---:|---|---|---|']
    for r in prices:
        lines.append(f"| {r['TICKER']} | {r['VALID_OBSERVATIONS']} | {r['FIRST_PRICE_DATE']} | {r['LAST_PRICE_DATE']} | {r['STATUS']} |")
    lines += ['', '| ON | PN | Pregões comuns |','|---|---|---:|']
    for r in pairs:
        lines.append(f"| {r['TICKER_ON']} | {r['TICKER_PN']} | {r['COMMON_OBSERVATIONS']} |")
    lines += ['', '## Ocorrências', '']
    for status_name, count in sorted(Counter(r['STATUS'] for r in issues).items()):
        lines.append(f'- {status_name}: {count}')
    lines += ['', '## Limitações','', '- ZIP presente não comprova integridade ou versão.', '- SUCCESS não comprova correção contábil.', '- Cobertura baseada no índice, não em todos os trimestres teóricos.', '- Preços Close dos CSVs; ajuste societário não validado.', '- Não há calendário oficial de pregões; pares usam interseção de datas válidas.', '- LPA geral não é tratado como LPA específico de ON/PN; Units exigem metodologia própria.', '- Interseção trimestral é preliminar: não calcula preço trimestral nem FCL isolado.', '- Preço posterior à divulgação é apenas diagnóstico, não alinhamento econométrico definitivo.', '- Lacunas trimestrais são diagnósticos de calendário entre a primeira e última referência; exercícios não coincidentes com o ano civil exigem revisão.', '- Auditoria pode refletir coleta em andamento.']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    for k,v in summary.items():
        print(f'{k}: {v}')
    for r in prices:
        print(f"{r['TICKER']}: {r['VALID_OBSERVATIONS']} preços válidos ({r['FIRST_PRICE_DATE']} a {r['LAST_PRICE_DATE']})")
    for r in pairs:
        print(f"{r['TICKER_ON']}/{r['TICKER_PN']}: {r['COMMON_OBSERVATIONS']} pregões comuns")
    print(f'Resultados: {out}')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--company',type=int)
    main(parser.parse_args().company)
