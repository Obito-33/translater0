import os,uuid,time,shutil,threading,ipaddress,socket,tempfile
from pathlib import Path
from urllib.parse import urlparse,urljoin
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI,UploadFile,File,Form,HTTPException
from fastapi.responses import FileResponse,HTMLResponse
from fastapi.staticfiles import StaticFiles
from .pipeline import process,probe
ROOT=Path(os.getenv("TEMP_ROOT",tempfile.gettempdir()))/"jesus-translator"; ROOT.mkdir(parents=True,exist_ok=True)
JOBS={}; MAX_BYTES=int(os.getenv("MAX_UPLOAD_MB","1024"))*1024*1024
def safe_url(value):
 p=urlparse(value)
 if p.scheme not in ("http","https") or not p.hostname: raise ValueError("Use a direct HTTP or HTTPS MP4 link.")
 if not p.path.lower().endswith(".mp4"): raise ValueError("This is not a direct MP4 file. Upload a permitted video instead; platform pages and restricted links are unsupported.")
 try:
  if any(not ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(p.hostname,None)): raise ValueError("Private or local video URLs are not allowed.")
 except socket.gaierror: raise ValueError("The video host could not be reached.")
 return value
def fetch(url,dest):
 current=safe_url(url)
 with httpx.Client(follow_redirects=False,timeout=httpx.Timeout(30,read=180)) as c:
  for _ in range(4):
   with c.stream("GET",current) as r:
    if r.status_code in (301,302,303,307,308):
     loc=r.headers.get("location")
     if not loc: raise ValueError("Source redirect is invalid.")
     current=safe_url(urljoin(current,loc)); continue
    r.raise_for_status()
    if "text/html" in r.headers.get("content-type","").lower(): raise ValueError("The link opens a web page, not a video. Upload a permitted MP4.")
    if int(r.headers.get("content-length","0") or 0)>MAX_BYTES: raise ValueError("Video exceeds the configured server size limit.")
    total=0
    with open(dest,"wb") as f:
     for part in r.iter_bytes(1024*1024):
      total+=len(part)
      if total>MAX_BYTES: raise ValueError("Video exceeds the configured server size limit.")
      f.write(part)
    return
 raise ValueError("Too many source redirects.")
def cleanup_loop():
 while True:
  time.sleep(int(os.getenv("CLEANUP_INTERVAL_MINUTES","15"))*60); now=time.time()
  for path in list(ROOT.iterdir()):
   try:
    job=JOBS.get(path.name,{}); expiry=job.get("expires",path.stat().st_mtime+float(os.getenv("JOB_TTL_HOURS","6"))*3600)
    if now>expiry and job.get("stage") not in {"queued","fetching","extracting","transcribing","translating","voice","sync","render"}:
     shutil.rmtree(path,ignore_errors=True); JOBS.pop(path.name,None)
   except Exception: pass
@asynccontextmanager
async def lifespan(app):
 threading.Thread(target=cleanup_loop,daemon=True).start(); yield
app=FastAPI(title="JESUS TRANSLATOR",lifespan=lifespan); app.mount("/static",StaticFiles(directory="web"),name="static")
@app.get("/",response_class=HTMLResponse)
def home(): return Path("web/index.html").read_text(encoding="utf-8")
@app.post("/api/jobs")
async def create_job(url:str=Form(""),video:UploadFile|None=File(None)):
 if not url.strip() and not video: raise HTTPException(400,"Paste a direct MP4 URL or choose a video.")
 jid=uuid.uuid4().hex; folder=ROOT/jid; folder.mkdir(); source=folder/"source.mp4"
 job={"id":jid,"stage":"validating","progress":1,"message":"Validating video","created":time.time(),"updated":time.time()}; JOBS[jid]=job
 try:
  if video:
   if video.content_type not in ("video/mp4","application/mp4","application/octet-stream") and not (video.filename or "").lower().endswith(".mp4"): raise ValueError("Upload an MP4 video file.")
   total=0
   with open(source,"wb") as out:
    while True:
     block=await video.read(1024*1024)
     if not block: break
     total+=len(block)
     if total>MAX_BYTES: raise ValueError("Video exceeds the configured server size limit.")
     out.write(block)
  else:
   job.update(stage="fetching",message="Fetching permitted direct MP4"); fetch(url.strip(),source)
  duration=probe(source)
  if duration<=0: raise ValueError("Could not read video duration.")
  if duration>3600: raise ValueError("Videos longer than 60 minutes are not supported.")
  job["duration"]=duration; job.update(stage="queued",message="Video validated; processing started")
  threading.Thread(target=process,args=(job,source,folder),daemon=True).start()
 except Exception as e:
  shutil.rmtree(folder,ignore_errors=True); JOBS.pop(jid,None); raise HTTPException(400,str(e))
 return {"job_id":jid,"status_url":f"/api/jobs/{jid}"}
@app.get("/api/jobs/{job_id}")
def status(job_id:str):
 job=JOBS.get(job_id)
 if not job: raise HTTPException(404,"Temporary job expired or not found.")
 return {k:v for k,v in job.items() if k!="output"}
@app.get("/api/jobs/{job_id}/download")
def result(job_id:str):
 job=JOBS.get(job_id)
 if not job or job.get("stage")!="ready": raise HTTPException(404,"Translated video is not ready.")
 output=Path(job["output"])
 if not output.exists(): raise HTTPException(404,"Temporary video has expired.")
 return FileResponse(output,filename="jesus-translator-tamil.mp4",media_type="video/mp4")
