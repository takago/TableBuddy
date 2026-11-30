import time, csv, io, json, pathlib, threading, webbrowser, argparse, secrets, datetime, math, decimal
from contextlib import contextmanager
import duckdb, sqlglot, httpx, openpyxl, uvicorn
from sqlglot import exp
from fastapi import FastAPI, UploadFile, File, Request, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .config import load_settings, save_settings, config_path
from .tls import create_ssl_context
from .sorting import sort_rows

app=FastAPI(); root=pathlib.Path(__file__).parent; lock=threading.RLock()
con=duckdb.connect(':memory:',config={'enable_external_access':'false','memory_limit':'512MB','threads':'2'})
meta={}; raw={}; results={}; history=[]; history_scope=None; next_table=0; jobs={}; job_lock=threading.Lock(); token=secrets.token_urlsafe(32)
MAX_ROWS=100000; MAX_RESULT=10000; MAX_UPLOAD=30*1024*1024
app.mount('/static',StaticFiles(directory=root/'static'),name='static')
@app.middleware('http')
async def guard(req:Request, call_next):
    if req.headers.get('host','').split(':')[0] not in ('127.0.0.1','localhost'):
        return Response('Invalid host',403)
    if req.method!='GET' or req.url.path.startswith('/api/'):
        if req.headers.get('x-tablebuddy-token')!=token: return Response('Forbidden',403)
    return await call_next(req)
@app.get('/')
def index(): return HTMLResponse((root/'static/index.html').read_text(encoding='utf-8').replace('__TOKEN__',token))
class Settings(BaseModel):
    base: str
    key: str = ''
    model: str = ''
    port: int = 8765
    ca_file: str = ''

@app.get('/api/settings')
def get_settings():
    try:
        return load_settings()
    except (OSError, ValueError) as e:
        raise HTTPException(400, '設定の読み込みに失敗しました: '+str(e))

@app.post('/api/settings')
def put_settings(q: Settings):
    try:
        with lock:
            save_settings({'base':q.base, 'key':q.key, 'model':q.model, 'port':q.port, 'ca_file':q.ca_file})
        return {'ok':True}
    except (OSError, ValueError) as e:
        raise HTTPException(400, '設定の保存に失敗しました: '+str(e))

def qi(s): return '"'+s.replace('"','""')+'"'
def clean(v):
    if isinstance(v,(datetime.date,datetime.time)): return v.isoformat()
    if isinstance(v,decimal.Decimal): return str(v)
    if isinstance(v,float) and not math.isfinite(v): return None
    if isinstance(v,(str,int,float,bool)) or v is None: return v
    return str(v)
def names(row):
    out=['__source_row']
    for i,v in enumerate(row):
        n=str(v).strip() if v is not None else ''; n=n or f'column_{i+1}'; base=n; k=2
        while n.casefold() in {x.casefold() for x in out}: n=f'{base}_{k}'; k+=1
        out.append(n)
    return out

def register(file,sheet,rows,header,upload_id=None):
    if not rows or header<1 or header>len(rows): raise ValueError('ヘッダー行がありません')
    width=max(map(len,rows)); rows=[list(r)+[None]*(width-len(r)) for r in rows]; cols=names(rows[header-1]); data=[]; types=[]
    for i in range(width):
        vs=[r[i] for r in rows[header:] if r[i] is not None and r[i]!='']
        # CSV strings remain strings; numeric conversion only when unambiguous and no leading zeros.
        idcol=any(x in cols[i+1].lower() for x in ('番号','学籍','id','コード','郵便'))
        numeric=not idcol and bool(vs) and all(isinstance(v,(int,float)) and not isinstance(v,bool) or isinstance(v,str) and __import__('re').fullmatch(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?',v) for v in vs)
        types.append('DOUBLE' if numeric else 'VARCHAR')
    for j,r in enumerate(rows[header:],header+1):
        if all(v is None or v=='' for v in r): continue
        data.append([j]+[None if v is None or v=='' else float(v) if t=='DOUBLE' else str(clean(v)) for v,t in zip(r,types)])
    global next_table
    next_table+=1
    name='t'+str(next_table); con.execute(f'CREATE TABLE {name} ({qi(cols[0])} BIGINT, '+', '.join(qi(c)+' '+t for c,t in zip(cols[1:],types))+')')
    if data: con.executemany(f'INSERT INTO {name} VALUES ('+','.join('?' for _ in cols)+')',data)
    meta[name]={'table':name,'upload_id':upload_id or secrets.token_hex(8),'file':file,'sheet':sheet,'header':header,'rows':len(data),'columns':dict(zip(cols,['BIGINT']+types))}; raw[name]=[[j]+r for j,r in enumerate(rows[header:],header+1) if any(v is not None and v!='' for v in r)]
@app.post('/api/upload')
async def upload(file:UploadFile=File(...),header:int=1):
    b=await file.read(MAX_UPLOAD+1); name=pathlib.Path(file.filename or 'file').name
    if len(b)>MAX_UPLOAD: raise HTTPException(400,'ファイル上限30MB')
    sheets=[]
    try:
        if name.lower().endswith('.xlsx'):
            w=openpyxl.load_workbook(io.BytesIO(b),read_only=True,data_only=True)
            for s in w:
                if (s.max_row or 0)>MAX_ROWS or (s.max_column or 0)>500: raise ValueError('シート上限100000行・500列')
                rr=[]
                for row in s.iter_rows():
                    vals=[]
                    for c in row:
                        v=c.value
                        if isinstance(v,int) and getattr(c,'number_format',None) and set(c.number_format)=={'0'}: v=str(v).zfill(len(c.number_format))
                        vals.append(clean(v))
                    rr.append(vals)
                    if len(rr)>MAX_ROWS or len(vals)>500: raise ValueError('シート上限超過')
                if any(any(v is not None for v in r) for r in rr): sheets.append((s.title,rr))
            w.close()
        elif name.lower().endswith(('.csv','.tsv')):
            try: txt=b.decode('utf-8-sig')
            except UnicodeDecodeError: txt=b.decode('cp932')
            rr=list(csv.reader(io.StringIO(txt),delimiter='\t' if name.lower().endswith('.tsv') else ',')); sheets=[('',rr)]
        else: raise ValueError('CSV/TSV/XLSXのみ対応')
        if not sheets: raise ValueError('空のファイル')
        with lock:
            before=set(meta); con.execute('BEGIN')
            try:
                upload_id=secrets.token_hex(8)
                for s,rr in sheets:
                    if len(rr)>MAX_ROWS or max(map(len,rr),default=0)>500: raise ValueError('行列数上限超過')
                    register(name,s,rr,header,upload_id)
                con.execute('COMMIT')
            except Exception:
                con.execute('ROLLBACK')
                for k in set(meta)-before: meta.pop(k); raw.pop(k)
                raise
        return list(meta.values())
    except Exception as e: raise HTTPException(400,str(e))
@app.get('/api/tables')
def tables(): return list(meta.values())
@app.post('/api/delete/{upload_id}')
def delete_file(upload_id:str):
    with lock:
        keys=[k for k,v in meta.items() if v['upload_id']==upload_id]
        if not keys: raise HTTPException(404,'不明なファイル')
        for k in keys:
            con.execute('DROP TABLE '+qi(k)); del meta[k]; del raw[k]
        results.clear(); history.clear()
    return {'ok':True}
@app.get('/api/raw/{name}')
def view(name:str,offset:int=0,limit:int=200,search:str='',sort:int=-1,desc:bool=False):
    with lock:
        if name not in raw: raise HTTPException(404,'不明なテーブル')
        cols=list(meta[name]['columns'])[1:]; rows=raw[name]
        if search: rows=[r for r in rows if any(search.casefold() in str(v).casefold() for v in r[1:] if v is not None)]
        if 0<=sort<len(cols):
            rows=sort_rows(rows,sort+1,desc)
        offset=max(0,offset); limit=max(1,min(200,limit)); page=rows[offset:offset+limit]
        return {'rows':[r[1:] for r in page],'row_numbers':[r[0] for r in page],'total':len(rows),'offset':offset,'columns':cols}
ALLOWED_FUNCS={'count','sum','avg','min','max','median','stddev','stddev_pop','stddev_samp','variance','var_pop','var_samp','corr','covar_pop','covar_samp','quantile_cont','quantile_disc','round','abs','floor','ceil','ceiling','coalesce','nullif','cast','try_cast','lower','upper','trim','length','substring','concat','replace','row_number','rank','dense_rank','lag','lead','date_trunc','extract','greatest','least','if','case','and','or','not','in','between','is','like','ilike','regexp_matches','strptime','try_strptime','strftime','count_if','approx_count_distinct'}
def scope_snapshot(mode='all', selected=''):
    with lock:
        if mode not in ('all','file','sheet'): raise ValueError('不正な分析対象')
        if mode!='all' and selected not in meta: raise ValueError('対象のシートを選択してください')
        items=[dict(v) for k,v in meta.items() if mode=='all' or (mode=='sheet' and k==selected) or (mode=='file' and v['upload_id']==meta[selected]['upload_id'])]
        if not items: raise ValueError('分析対象のデータがありません')
        return {'mode':mode,'tables':items}

def scope_key(scope):
    return (scope['mode'], tuple((v['table'],v['upload_id']) for v in scope['tables']))

def source_info(v):
    return {k:v[k] for k in ('table','upload_id','file','sheet')}

def validate(sql, scope=None, with_sources=False):
    allowed=set(meta) if scope is None else {v['table'] for v in scope['tables']}
    trees=sqlglot.parse(sql,read='duckdb')
    if len(trees)!=1 or not isinstance(trees[0],(exp.Select,exp.Union,exp.Intersect,exp.Except)): raise ValueError('SELECT系の単一SQLのみ許可')
    tree=trees[0]; ctes={x.alias_or_name.casefold() for x in tree.find_all(exp.CTE)}
    # Registered table names cannot be shadowed by CTEs (including out-of-scope tables).
    if ctes & set(meta): raise ValueError('CTE名と登録テーブル名の重複は禁止')
    referenced=set()
    for t in tree.find_all(exp.Table):
        name=t.name.casefold()
        if not isinstance(t.this,exp.Identifier) or t.db or t.catalog or name not in allowed|ctes: raise ValueError('分析対象外のテーブルへのアクセス禁止: '+t.name)
        if name in allowed: referenced.add(name)
    for f in tree.find_all(exp.Func):
        name=(f.name if isinstance(f,exp.Anonymous) else f.sql_name()).lower()
        if name not in ALLOWED_FUNCS: raise ValueError('未許可の関数: '+name)
    actual=tree.sql(dialect='duckdb')
    return (actual, referenced) if with_sources else actual
def run_sql(sql, scope=None):
    with lock:
        if scope is None: scope=scope_snapshot()
        if any(v['table'] not in meta or meta[v['table']]['upload_id']!=v['upload_id'] for v in scope['tables']): raise ValueError('分析対象が変更されました．再実行してください')
        started=time.monotonic(); actual, referenced=validate(sql,scope,True); timer=threading.Timer(15,con.interrupt); timer.start()
        try:
            cur=con.execute(f'SELECT * FROM ({actual}) AS _result LIMIT {MAX_RESULT+1}'); cols=[d[0] for d in cur.description]; rows=cur.fetchall()
        finally: timer.cancel(); timer.join()
        if len(rows)>MAX_RESULT: raise ValueError('結果が10000行を超えました．条件を絞ってください')
        rid=secrets.token_hex(8); r={'id':rid,'sql':actual,'elapsed':round(time.monotonic()-started,4),'scope':{'mode':scope['mode'],'tables':[source_info(v) for v in scope['tables']]},'sources':[source_info(v) for v in scope['tables'] if v['table'] in referenced],'columns':cols,'rows':[[clean(v) for v in row] for row in rows]}; results[rid]=r; return r
class SQL(BaseModel): sql:str; scope:str='all'; selected:str=''
@app.post('/api/sql')
def sql(q:SQL):
    try: return run_sql(q.sql,scope_snapshot(q.scope,q.selected))
    except Exception as e: raise HTTPException(400,str(e))
class Chat(BaseModel): question:str; base:str; key:str=''; model:str; ca_file:str=''; job_id:str=''; scope:str='all'; selected:str=''
@app.get('/api/progress/{job_id}')
def progress(job_id:str):
    with job_lock: return dict(jobs.get(job_id,{}))
@app.post('/api/cancel/{job_id}')
def cancel(job_id:str):
    with job_lock:
        jobs.setdefault(job_id,{})['cancelled']=True
    return {'ok':True}
@app.post('/api/chat')
def chat(q:Chat):
    global history_scope
    try: scope=scope_snapshot(q.scope,q.selected)
    except ValueError as e: raise HTTPException(400,str(e))
    key=scope_key(scope)
    with lock:
        if key!=history_scope: history.clear(); history_scope=key
        prior=list(history[-12:])
    public_scope={'mode':scope['mode'],'tables':[source_info(v) for v in scope['tables']]}
    def stage(label):
        with job_lock:
            j=jobs.setdefault(q.job_id,{})
            if j.get('cancelled'): raise ValueError('分析を中止しました')
            j['stage']=label
    # Explicitly configured endpoint; no cloud default. No arbitrary tools other than validated SQL.
    sys='あなたは表データ分析助手です．日本語で応答．選定基準が曖昧なら質問し，勝手に決めない．SQLはDuckDB方言．登録テーブルのみ．__source_rowは元の行番号．空欄はNULL．結果を捏造しない．説明は質問への直接的な回答を1〜2文で簡潔に述べる．実行結果にない数値や単位を推測しない．集計列には意味が明確な日本語の別名を付ける．execute_sqlで実際に計算する．最終表示するSQL結果IDを result_id に指定する．最終応答はJSONのみ {"message":"説明","result_id":null}．分析対象として指定されたテーブルのみ参照できる．全体を求める質問では対象内の関連する全テーブルを確認し，必要ならUNION ALLなどを使用する．テーブル情報: '+json.dumps(scope['tables'],ensure_ascii=False)
    messages=[{'role':'system','content':sys}]+prior+[{'role':'user','content':q.question}]; logs=[]; local={}
    tool={'type':'function','function':{'name':'execute_sql','description':'登録済みテーブルへの読み取り専用SQLを実行する','parameters':{'type':'object','properties':{'sql':{'type':'string'}},'required':['sql']}}}
    try:
        with httpx.Client(timeout=120,follow_redirects=False,trust_env=False,verify=create_ssl_context(q.ca_file)) as client:
            for _ in range(8):
                stage('LLM応答待ち')
                resp=client.post(q.base.rstrip('/')+'/chat/completions',headers={'Authorization':'Bearer '+q.key},json={'model':q.model,'messages':messages,'tools':[tool],'temperature':0}); resp.raise_for_status(); m=resp.json()['choices'][0]['message']; calls=m.get('tool_calls') or []; messages.append({'role':'assistant','content':m.get('content') or '',**({'tool_calls':calls} if calls else {})})
                stage('LLM応答を確認中')
                if not calls:
                    txt=m.get('content') or ''; txt=txt.strip(); txt=txt.removeprefix('```json').removeprefix('```').removesuffix('```').strip(); final=json.loads(txt); rid=final.get('result_id'); r=local.get(rid)
                    with lock:
                        if key==history_scope and all(v['table'] in meta and meta[v['table']]['upload_id']==v['upload_id'] for v in scope['tables']):
                            history.extend([{'role':'user','content':q.question},{'role':'assistant','content':json.dumps(final,ensure_ascii=False)}])
                    return {'message':str(final.get('message','')),'result':r,'logs':logs,'scope':public_scope}
                for call in calls:
                    stage('SQL検証・実行中')
                    try:
                        if call['function']['name']!='execute_sql': raise ValueError('未知のツール')
                        s=json.loads(call['function']['arguments'])['sql']; r=run_sql(s,scope); local[r['id']]=r; logs.append({'sql':r['sql'],'count':len(r['rows']),'elapsed':r['elapsed'],'sources':r['sources']}); payload={**r,'rows':r['rows'][:100],'total':len(r['rows']),'preview_only':len(r['rows'])>100}
                    except Exception as e: payload={'error':str(e)}; logs.append(payload)
                    messages.append({'role':'tool','tool_call_id':call['id'],'content':json.dumps(payload,ensure_ascii=False)})
        raise ValueError('ツール呼び出し上限')
    except Exception as e: raise HTTPException(400,{'error':str(e),'logs':logs})
    finally:
        with job_lock: jobs.pop(q.job_id,None)
@app.get('/api/export/{rid}/{fmt}')
def export(rid:str,fmt:str,fields:str=""):
    if rid not in results: raise HTTPException(404,'結果なし')
    r=results[rid]
    if fields:
        try:
            indices=[int(v) for v in fields.split(',')]
            if not indices or len(set(indices))!=len(indices) or any(i<0 or i>=len(r['columns']) for i in indices): raise ValueError()
        except ValueError: raise HTTPException(400,'不正なフィールド指定')
        r={'columns':[r['columns'][i] for i in indices],'rows':[[row[i] for i in indices] for row in r['rows']]}
    def safe(v): return "'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v
    if fmt=='csv':
        f=io.StringIO(); w=csv.writer(f); w.writerow([safe(v) for v in r['columns']]); w.writerows([[safe(v) for v in row] for row in r['rows']]); b=f.getvalue().encode('utf-8-sig'); typ='text/csv'
    elif fmt=='xlsx':
        w=openpyxl.Workbook(); s=w.active
        for row in [r['columns']]+r['rows']:
            s.append(row)
            for c in s[s.max_row]:
                if isinstance(c.value,str): c.data_type='s'
        f=io.BytesIO(); w.save(f); b=f.getvalue(); typ='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else: raise HTTPException(400,'不明な形式')
    return Response(b,media_type=typ,headers={'Content-Disposition':f'attachment; filename=result.{fmt}'})
@app.post('/api/reset')
def reset():
    with lock:
        for t in meta: con.execute('DROP TABLE '+qi(t))
        meta.clear();raw.clear();results.clear();history.clear()
    return {'ok':True}
def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=None);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if a.port is None:
        try: a.port=load_settings()['port']
        except (OSError, ValueError) as e:
            print(f'設定読み込み失敗 ({config_path()}): {e}'); a.port=8765
    if not 1 <= a.port <= 65535: p.error('ポート番号は1〜65535です')
    if not a.no_browser: threading.Timer(1,lambda:webbrowser.open(f'http://127.0.0.1:{a.port}')).start()
    uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False)
if __name__=='__main__': main()
