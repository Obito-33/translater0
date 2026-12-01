import os, subprocess, time, json
from pathlib import Path
import httpx
from faster_whisper import WhisperModel

MODEL=None
def run(cmd):
 p=subprocess.run(cmd,capture_output=True,text=True,timeout=7200)
 if p.returncode: raise RuntimeError((p.stderr or "FFmpeg failed")[-1500:])
 return p.stdout
def probe(path):
 return float(json.loads(run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(path)]))["format"]["duration"])
def update(job,stage,percent,message): job.update(stage=stage,progress=int(percent),message=message,updated=time.time())
def translate(text):
 url=os.getenv("TRANSLATION_API_URL","").strip(); key=os.getenv("TRANSLATION_API_KEY","").strip()
 if not url or not key: raise RuntimeError("Translation is not configured. Set TRANSLATION_API_URL and TRANSLATION_API_KEY.")
 system="Translate English speech into natural conversational modern Indian Tamil. Preserve meaning, names and Christian/Biblical terminology. Use Tamil script and avoid unnecessary English. Return only the translation."
 r=httpx.post(url,headers={"Authorization":"Bearer "+key},json={"model":os.getenv("TRANSLATION_MODEL","gpt-4o-mini"),"temperature":0.2,"messages":[{"role":"system","content":system},{"role":"user","content":text}]},timeout=120); r.raise_for_status()
 return r.json()["choices"][0]["message"]["content"].strip()
def speak(text,destination):
 url=os.getenv("TTS_API_URL","").strip()
 if not url: raise RuntimeError("Tamil speech is not configured. Set TTS_API_URL to a Tamil TTS service.")
 headers={}; key=os.getenv("TTS_API_KEY","")
 if key: headers["Authorization"]="Bearer "+key
 r=httpx.post(url,headers=headers,json={"text":text,"voice":os.getenv("TTS_VOICE","ta-IN-PallaviNeural"),"speed":float(os.getenv("TTS_SPEED","1.0"))},timeout=180); r.raise_for_status()
 Path(destination).write_bytes(r.content)
 if len(r.content)<100: raise RuntimeError("TTS service returned empty audio.")
def process(job,source,workdir):
 global MODEL
 try:
  duration=probe(source)
  if duration>3600: raise ValueError("Videos longer than 60 minutes are not supported.")
  update(job,"extracting",5,"Extracting audio")
  wav=workdir/"source.wav"; run(["ffmpeg","-y","-i",str(source),"-vn","-ac","1","-ar","16000","-c:a","pcm_s16le",str(wav)])
  chunkdir=workdir/"chunks"; chunkdir.mkdir()
  run(["ffmpeg","-y","-i",str(wav),"-f","segment","-segment_time","30","-reset_timestamps","1","-c","copy",str(chunkdir/"%06d.wav")])
  chunks=sorted(chunkdir.glob("*.wav"))
  if not chunks: raise RuntimeError("No audio track was found.")
  if MODEL is None:
   update(job,"transcribing",8,"Loading English speech model")
   MODEL=WhisperModel(os.getenv("WHISPER_MODEL","small"),device=os.getenv("WHISPER_DEVICE","cpu"),compute_type=os.getenv("WHISPER_COMPUTE_TYPE","int8"))
  segments=[]
  for i,chunk in enumerate(chunks):
   update(job,"transcribing",10+int(25*i/max(1,len(chunks))),"Transcribing English speech")
   results,_=MODEL.transcribe(str(chunk),language="en",vad_filter=True,beam_size=3)
   for s in results:
    if s.text.strip(): segments.append({"start":i*30+s.start,"end":i*30+s.end,"text":s.text.strip()})
  if not segments: raise RuntimeError("No English speech was detected.")
  for i,s in enumerate(segments):
   update(job,"translating",36+int(19*i/len(segments)),"Translating into Modern Tamil"); s["ta"]=translate(s["text"])
  voice=workdir/"voice"; voice.mkdir()
  for i,s in enumerate(segments):
   update(job,"voice",56+int(23*i/len(segments)),"Generating Tamil voice")
   s["file"]=voice/f"{i:06d}.mp3"; speak(s["ta"],s["file"])
  update(job,"sync",80,"Synchronizing Tamil speech with video")
  inputs=["-i",str(source)]; filters=[]; labels=[]
  for i,s in enumerate(segments):
   inputs.extend(["-i",str(s["file"])]); label=f"a{i}"; delay=max(0,int(s["start"]*1000))
   filters.append(f"[{i+1}:a]aresample=48000,adelay={delay}|{delay}[{label}]"); labels.append(f"[{label}]")
  filters.append("".join(labels)+f"amix=inputs={len(labels)}:duration=longest:normalize=0[dub]")
  vol=max(0,min(1,float(os.getenv("ORIGINAL_AUDIO_VOLUME","0.12"))))
  filters.extend([f"[0:a]volume={vol}[bed]","[dub][bed]amix=inputs=2:duration=first:normalize=0[outa]"])
  output=workdir/"tamil-dub.mp4"
  update(job,"render",86,"Rendering final video")
  run(["ffmpeg","-y",*inputs,"-filter_complex",";".join(filters),"-map","0:v:0","-map","[outa]","-t",str(duration),"-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-b:a","192k","-movflags","+faststart",str(output)])
  job.update(stage="ready",progress=100,message="Ready to download",output=str(output),expires=time.time()+float(os.getenv("JOB_TTL_HOURS","6"))*3600)
 except Exception as e: job.update(stage="error",message=str(e)[:500],updated=time.time())
