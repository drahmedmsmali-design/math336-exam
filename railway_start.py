"""Install an authenticated release from private environment variables and start it."""
import os, sys, base64, hashlib, io, zipfile, shutil
from pathlib import Path, PurePosixPath
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
os.umask(0o077)
digest="25b6111c45f64e4a6e0c3bc02a9074cb7db54a70d6a5f2a84477c7c11fccc022"
root=Path("/data")
root.mkdir(exist_ok=True)
archive=root/"release.zip"
parts=[os.environ.pop("RELEASE_CHUNK_%02d"%i,"") for i in range(14)]
if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest()!=digest:
    payload="".join(parts)
    if len(payload)!=168360: raise RuntimeError("Encrypted release missing or incomplete")
    key=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=base64.b64decode("9kqcbNH7o0tw4I4Jj8ZakA=="),iterations=600000).derive(os.environ["EXAM_REPORT_PASSWORD"].encode())
    raw=AESGCM(key).decrypt(base64.b64decode("Xf2qlud2KuNZK7pd"),base64.b64decode(payload,validate=True),b"MATH336-V5-private-release")
    if hashlib.sha256(raw).hexdigest()!=digest:raise RuntimeError("Release integrity check failed")
    tmp=root/"release.tmp";tmp.write_bytes(raw);tmp.replace(archive)
del parts
raw=archive.read_bytes()
if hashlib.sha256(raw).hexdigest()!=digest:raise RuntimeError("Archive checksum mismatch")
stage=root/"extracting"
shutil.rmtree(stage,ignore_errors=True);stage.mkdir()
with zipfile.ZipFile(io.BytesIO(raw)) as z:
    for f in z.infolist():
        p=PurePosixPath(f.filename)
        if p.is_absolute() or ".." in p.parts or ((f.external_attr>>16)&0o170000)==0o120000:raise RuntimeError("Invalid archive entry")
    z.extractall(stage)
src=stage/"MATH336_Secure_Exam"
if not (src/"server.py").is_file():raise RuntimeError("Missing entry point")
app=root/"app"
shutil.rmtree(app,ignore_errors=True);src.rename(app);shutil.rmtree(stage)
# Presentation-only adjustment, applied after authenticating the original release.
js_path=app/"public"/"exam.js"
js=js_path.read_text(encoding="utf-8")
if js.count(" (Saudi time)")!=1:raise RuntimeError("Expected schedule label missing")
js=js.replace(" (Saudi time)","").replace("'Exam opens '+dt(w.open)","(w.now>=w.open&&w.now<=w.latestStart?'Exam is open':'Exam opens '+dt(w.open))")
js_path.write_text(js,encoding="utf-8")

state=Path(os.environ["EXAM_DATA_DIR"]);state.mkdir(parents=True,exist_ok=True)
os.chown(state,10001,10001);os.chmod(state,0o700)
os.chown(root,0,0);os.chmod(root,0o711);os.chmod(archive,0o600)
for d,dirs,files in os.walk(app):
    os.chown(d,0,10001);os.chmod(d,0o750)
    for name in files:
        f=Path(d)/name;os.chown(f,0,10001);os.chmod(f,0o640)
for k in list(os.environ):
    if k.startswith("RELEASE_") or k in ("BOOTSTRAP_CODE","RUNTIME_PROBE_CODE","SETUP_PASSWORD"):os.environ.pop(k,None)
print("MATH336 V5 release integrity verified.",flush=True)
os.chdir(app)
os.setgroups([]);os.setgid(10001);os.setuid(10001)
os.environ["HOME"]="/home/exam"
os.environ["XDG_CACHE_HOME"]=str(state/"cache")
Path(os.environ["XDG_CACHE_HOME"]).mkdir(exist_ok=True)
sys.path.insert(0,str(app))
import server
if server.DEV or len(server.ADMIN)<16 or not 16<=len(server.PASSWORD.encode())<=40 or server.ADMIN==server.PASSWORD or not server.ORIGIN.startswith("https://"):
    raise RuntimeError("Invalid production configuration")
assert len(server.ROSTER)==15 and len(set(server.ASSIGN.values()))==15
assert len(server.BANK["versions"])==15 and all(len(v)==30 for v in server.BANK["versions"])
assert server.OPEN==server.parse_time(os.environ["EXAM_OPEN_AT"]) and server.CLOSE==server.parse_time(os.environ["EXAM_CLOSE_AT"]) and server.CLOSE-server.OPEN>=server.DURATION
assert server.TEST_ID=="213006" and server.TEST_LIMIT==10
assert " (Saudi time)" not in (app/"public"/"exam.js").read_text(encoding="utf-8")
with server.connect() as c:
    assert c.execute("PRAGMA quick_check").fetchone()[0]=="ok"
assert all(server.professor_model_page(v).count(b'<section class="question">')==30 for v in range(1,16))
class ReadyHandler(server.Handler):
    def do_GET(self):
        if self.path=="/health":
            return self.send({"ok":True})
        return super().do_GET()
import threading
threading.Thread(target=server.sweep,daemon=True).start()
print("MATH336 READY: authenticated archive, schedule, persistent database, 15 unique models and 450 question instances verified.",flush=True)
server.ThreadingHTTPServer((os.getenv("HOST","0.0.0.0"),int(os.getenv("PORT","8137"))),ReadyHandler).serve_forever()

