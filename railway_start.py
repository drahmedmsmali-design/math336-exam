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
os.execv(sys.executable,[sys.executable,str(app/"server.py")])
