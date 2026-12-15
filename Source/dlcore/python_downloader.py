"""Threaded Python downloader prototype for SSURGO Portal."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from zipfile import ZipFile, BadZipFile
import os, shutil, threading, time, uuid
import requests
import config
from template_logger import tlogger

MAX_WORKERS = 12
MAX_ATTEMPTS = 3
CONNECT_TIMEOUT = 15
READ_TIMEOUT = 120
CHUNK_SIZE = 1024 * 1024
RETRY_DELAYS = (5, 15)

@dataclass
class Job:
    job_id: str; destination: str; overwrite: bool; items: list
    cancel_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    events: list = field(default_factory=list)
    status: str = 'starting'; completed: int = 0; succeeded: int = 0; failed: int = 0
    started: float = field(default_factory=time.time)
    def emit(self, e):
        with self.lock: self.events.append(e)
    def snapshot(self):
        with self.lock:
            events=self.events[:]; self.events.clear()
            return {'jobId':self.job_id,'status':self.status,'total':len(self.items),'completed':self.completed,
                    'succeeded':self.succeeded,'failed':self.failed,'events':events}

_jobs={}; _jobs_lock=threading.Lock()

def _validate_destination(path):
    path=os.path.abspath(os.path.expanduser(path))
    if not os.path.isdir(path): raise ValueError(f'Download folder does not exist: {path}')
    if not os.access(path,os.W_OK): raise PermissionError(f'Download folder is not writable: {path}')
    return path

def _extract(zip_path,destination,overwrite):
    with ZipFile(zip_path,'r') as z:
        if not z.infolist(): raise BadZipFile('Downloaded ZIP contains no files.')
        bad=z.testzip()
        if bad: raise BadZipFile(f'CRC validation failed for {bad}')
        for m in z.infolist():
            target=os.path.abspath(os.path.join(destination,m.filename))
            if os.path.commonpath([destination,target]) != destination: raise BadZipFile(f'Unsafe ZIP path: {m.filename}')
            if m.is_dir(): continue
            if overwrite or not os.path.exists(target):
                os.makedirs(os.path.dirname(target),exist_ok=True)
                with z.open(m) as src, open(target,'wb') as dst: shutil.copyfileobj(src,dst,CHUNK_SIZE)

def _one(job,item):
    symbol=item['areaSymbol']; filename=item['fileName']; url=config.get('wssDownloadUrl')+filename
    part=os.path.join(job.destination,filename+'.part'); last=None
    for attempt in range(1,MAX_ATTEMPTS+1):
        if job.cancel_event.is_set(): return {'areaSymbol':symbol,'fileName':filename,'cancelled':True}
        started=time.time(); count=0
        try:
            if os.path.exists(part): os.remove(part)
            job.emit({'type':'attempt','areaSymbol':symbol,'attempt':attempt})
            with requests.get(url,stream=True,timeout=(CONNECT_TIMEOUT,READ_TIMEOUT),allow_redirects=True) as r:
                r.raise_for_status(); hdr=r.headers.get('Content-Length'); expected=int(hdr) if hdr and hdr.isdigit() else None
                with open(part,'wb') as f:
                    for chunk in r.iter_content(CHUNK_SIZE):
                        if job.cancel_event.is_set(): raise InterruptedError('cancelled')
                        if chunk: f.write(chunk); count+=len(chunk)
            if expected is not None and count != expected: raise IOError(f'Incomplete download: expected {expected} bytes, received {count}')
            _extract(part,job.destination,job.overwrite); os.remove(part)
            elapsed=round(time.time()-started,1)
            tlogger.info(f'Python downloader completed {symbol}: {count} bytes in {elapsed}s on attempt {attempt}.')
            return {'areaSymbol':symbol,'areaName':item.get('areaName',''),'fileName':filename,'success':True,
                    'attempts':attempt,'bytes':count,'seconds':elapsed}
        except InterruptedError:
            if os.path.exists(part): os.remove(part)
            return {'areaSymbol':symbol,'fileName':filename,'cancelled':True}
        except Exception as e:
            last=e
            try:
                if os.path.exists(part): os.remove(part)
            except OSError: pass
            tlogger.warning(f'Python downloader attempt {attempt}/{MAX_ATTEMPTS} failed for {symbol}: {e}')
            if attempt < MAX_ATTEMPTS and not job.cancel_event.is_set(): time.sleep(RETRY_DELAYS[attempt-1])
    return {'areaSymbol':symbol,'areaName':item.get('areaName',''),'fileName':filename,'success':False,
            'attempts':MAX_ATTEMPTS,'error':str(last)}

def _run(job):
    try:
        job.status='downloading'; workers=min(MAX_WORKERS,max(1,len(job.items)))
        job.emit({'type':'phase','message':f'Downloading {len(job.items)} survey areas with {workers} Python connections...'})
        tlogger.info(f'Python downloader job {job.job_id}: {len(job.items)} areas, {workers} workers.')
        with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='ssa-download') as ex:
            fs={ex.submit(_one,job,item):item for item in job.items}
            for f in as_completed(fs):
                item=fs[f]
                try: result=f.result()
                except Exception as e: result={'areaSymbol':item['areaSymbol'],'fileName':item['fileName'],'success':False,'error':str(e)}
                job.completed+=1
                if result.get('cancelled'): job.emit({'type':'cancelled-item',**result})
                elif result.get('success'): job.succeeded+=1; job.emit({'type':'result',**result})
                else: job.failed+=1; job.emit({'type':'result',**result})
        job.status='cancelled' if job.cancel_event.is_set() else ('completed-with-errors' if job.failed else 'completed')
        job.emit({'type':'finished','status':job.status,'total':len(job.items),'completed':job.completed,'succeeded':job.succeeded,'failed':job.failed})
        tlogger.info(f'Python downloader job {job.job_id} finished: status={job.status}; success={job.succeeded}; failed={job.failed}; total={len(job.items)}; elapsed={time.time()-job.started:.1f}s.')
    except Exception as e:
        job.status='error'; job.emit({'type':'fatal','error':str(e)}); tlogger.error(f'Python downloader fatal error: {e}')

def start(destination,overwrite,items):
    destination=_validate_destination(destination)
    clean=[]; seen=set()
    for x in items:
        if isinstance(x, (list, tuple)) and len(x) >= 2:
            symbol = str(x[0]).strip().upper()
            filename = str(x[1]).strip()
            area_name = ''
        elif isinstance(x, dict):
            symbol = str(x.get('areaSymbol', '')).strip().upper()
            filename = str(x.get('fileName', '')).strip()
            area_name = x.get('areaName', '')
        else:
            raise ValueError('Each download requires an areaSymbol and fileName.')
        if not symbol or not filename:
            raise ValueError('Each download requires an areaSymbol and fileName.')
        if symbol in seen:
            continue
        seen.add(symbol)
        clean.append({'areaSymbol': symbol, 'areaName': area_name, 'fileName': filename})
    if not clean: raise ValueError('No survey areas were supplied.')
    job=Job(uuid.uuid4().hex,destination,bool(overwrite),clean)
    with _jobs_lock: _jobs[job.job_id]=job
    threading.Thread(target=_run,args=(job,),daemon=True,name=f'download-{job.job_id[:8]}').start()
    return job.snapshot()

def status(job_id):
    with _jobs_lock: job=_jobs.get(job_id)
    if not job: raise KeyError('Unknown download job.')
    return job.snapshot()

def cancel(job_id):
    with _jobs_lock: job=_jobs.get(job_id)
    if not job: raise KeyError('Unknown download job.')
    job.cancel_event.set(); return {'jobId':job_id,'status':'cancelling'}
