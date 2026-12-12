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

# Apply the final login and time-window changes to the verified original release.
def replace_once(source,old,new):
    if source.count(old)!=1:raise RuntimeError("Unexpected release source while applying approved patch")
    return source.replace(old,new,1)
server_path=app/"server.py"
code=server_path.read_text(encoding="utf-8")
code=replace_once(code,"def admission(c,sid):","LATEST_START=parse_time(os.getenv('EXAM_LATEST_START_AT','')) or (CLOSE-DURATION if CLOSE else 0)\nif OPEN and not OPEN<=LATEST_START<CLOSE:raise RuntimeError('Invalid latest-start time.')\ndef admission(c,sid):")
code=replace_once(code,"not OPEN<=t<=CLOSE-DURATION","not OPEN<=t<=LATEST_START")
code=replace_once(code,"'latestStart':CLOSE-DURATION if CLOSE else 0","'latestStart':LATEST_START")
# Require an explicit affirmative declaration for new admissions; preserve existing attempts.
code=replace_once(code,"    limit=admission(c,sid)","    if b.get('integrityAccepted') is not True:raise Problem('Accept the declaration and continue. If your page was opened before the update, reload it before starting.',403)\n    limit=admission(c,sid)")
# Isolated faculty review mode; no production roster lookup or database access.
code=replace_once(code,"PASSWORD=os.getenv('EXAM_REPORT_PASSWORD','');","REVIEW=ContextVar('faculty_review',default=False)\nREVIEW_DB=DATA/'faculty_review.sqlite3'\nREVIEW_PATH='/review/'+os.environ['EXAM_REVIEW_KEY']\nREVIEW_PASSWORD=os.environ['EXAM_REVIEW_REPORT_PASSWORD']\nPASSWORD=os.getenv('EXAM_REPORT_PASSWORD','');")
code=replace_once(code,"if PRACTICE.get():return now()+DURATION","if PRACTICE.get() or REVIEW.get():return now()+DURATION")
code=replace_once(code,"sqlite3.connect(PRACTICE_DB if PRACTICE.get() else DB,","sqlite3.connect(REVIEW_DB if REVIEW.get() else (PRACTICE_DB if PRACTICE.get() else DB),")
code=code.replace("ROSTER.get(r['id'],{}).get('absence','')","'' if REVIEW.get() else ROSTER.get(r['id'],{}).get('absence','')")
code=replace_once(code,"if sid not in ROSTER and sid!=TEST_ID:raise Problem('University ID is not registered for this exam.',403)","if not REVIEW.get() and sid not in ROSTER and sid!=TEST_ID:raise Problem('University ID is not registered for this exam.',403)")
code=replace_once(code,"registered=(ROSTER.get(sid,{}).get('name') or '').strip()","registered='' if REVIEW.get() else (ROSTER.get(sid,{}).get('name') or '').strip()")
code=replace_once(code,"if sid==TEST_ID else sid","if sid==TEST_ID or REVIEW.get() else sid")
code=replace_once(code,"if count >= (TEST_LIMIT if sid==TEST_ID else 1):","if not REVIEW.get() and count >= (TEST_LIMIT if sid==TEST_ID else 1):")
code=replace_once(code,"'attendance':ROSTER.get(sid,{}).get('absence','')","'attendance':'' if REVIEW.get() else ROSTER.get(sid,{}).get('absence','')")
code=replace_once(code,"if sid==TEST_ID else ASSIGN[sid]","if sid==TEST_ID or REVIEW.get() else ASSIGN[sid]")
code=replace_once(code,"derive(PASSWORD.encode())","derive((REVIEW_PASSWORD if REVIEW.get() else PASSWORD).encode())")
code=replace_once(code,"user_pw=PASSWORD,","user_pw=REVIEW_PASSWORD if REVIEW.get() else PASSWORD,")
code=replace_once(code,'{"PRACTICE ONLY · " if PRACTICE.get() else ""}','{"FACULTY REVIEW ONLY · " if REVIEW.get() else ("PRACTICE ONLY · " if PRACTICE.get() else "")}')
code=replace_once(code,'{"PRACTICE" if PRACTICE.get() else "MATH336"}','{"REVIEW" if REVIEW.get() else ("PRACTICE" if PRACTICE.get() else "MATH336")}')
server_path.write_text(code,encoding="utf-8")
html_path=app/"public"/"Interactive_Exam.html"
page=html_path.read_text(encoding="utf-8")
page=replace_once(page,'id="integrityAgree">','id="integrityAgree" checked required>')
page=replace_once(page,'id="proctorOpt">','id="proctorOpt" checked>')
page=replace_once(page,'Press <b>Continue</b>','Review your choices and press <b>I agree &amp; continue</b>')
page=replace_once(page,'<button class="btn gold" type="submit">Continue &rarr;</button>','<button class="btn gold" type="submit">I agree &amp; continue &rarr; | أوافق وأتابع</button>')
page=replace_once(page,'75 minutes &mdash; timer starts when Question 1 appears','Up to 75 minutes &mdash; the timer ends no later than 21:30. Late starts receive the remaining time only.')
page=replace_once(page,'75 minutes &middot; 60 marks','Up to 75 minutes &middot; 60 marks')
page=replace_once(page,'Begin the exam &mdash; 75 minutes start now','Begin the exam &mdash; timer starts now (up to 75 minutes)')
page=replace_once(page,'The 75-minute countdown starts exactly when Question 1 is displayed.','The countdown starts when Question 1 is displayed and cannot continue past 21:30.')
css="""
#loginScreen #fullName,#loginScreen #uniId{box-sizing:border-box;width:100%;min-height:66px;padding:17px 19px;border:1px solid #99b4b8;border-bottom:2px solid #b99a56;border-radius:17px;background:linear-gradient(180deg,#fff 0%,#fbfdfc 62%,#edf3f2 100%);box-shadow:inset 0 2px 1px #fff,inset 0 -5px 12px #123d460d,0 8px 0 -4px #c6d5d2,0 10px 24px #0c2c351a,0 0 0 3px #d6b15924;font-size:clamp(16px,2vw,20px);font-weight:500;color:#16383f;transition:border-color .2s,box-shadow .2s}
#loginScreen #fullName::placeholder,#loginScreen #uniId::placeholder{color:#677b82}
#loginScreen #fullName:focus,#loginScreen #uniId:focus{border-color:#b78b3f;outline:2px solid #b78b3f;outline-offset:3px;box-shadow:inset 0 2px 1px #fff,0 8px 18px #0c2c3526,0 0 0 5px #d6b15933}
#loginScreen .pledge input[type=checkbox]{width:21px;height:21px;min-width:21px;accent-color:#195b59;transform:none;margin:3px 0 0;box-shadow:0 2px 7px #0c2c3526;cursor:pointer}
#loginScreen .pledge input:focus-visible{outline:2px solid #ad873d;outline-offset:3px}
"""
page=replace_once(page,"</style>",css+"\n</style>")
html_path.write_text(page,encoding="utf-8")
js=js_path.read_text(encoding="utf-8")
js=replace_once(js,'api("access",{id,name,bonus,token})','api("access",{id,name,bonus,token,integrityAccepted:$("integrityAgree").checked})')
js=replace_once(js,'async function startExam(){','async function startExam(){\n  if(!$("integrityAgree").checked){showScreen("loginScreen");return showLoginError("Accept the academic integrity declaration.","يجب الموافقة على إقرار النزاهة.",$("integrityAgree"));}')
js=replace_once(js,'bonus:session.bonus,token:session.token});','bonus:session.bonus,token:session.token,integrityAccepted:$("integrityAgree").checked});')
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
assert server.LATEST_START==server.parse_time("2026-12-09T20:40:00+03:00")
assert server.CLOSE==server.parse_time("2026-12-09T21:30:00+03:00")
assert server.schedule()["latestStart"]==server.LATEST_START
assert server.CLOSE-server.LATEST_START==50*60*1000
class NoExtension:
    def execute(self,*args):return self
    def fetchone(self):return None
real_now=server.now
try:
    server.now=lambda:server.LATEST_START
    assert server.admission(NoExtension(),server.TEST_ID)==server.CLOSE
    server.now=lambda:server.LATEST_START+1
    try:server.admission(NoExtension(),server.TEST_ID)
    except server.Problem as exc:assert exc.status==403
    else:raise RuntimeError("Late admission was not rejected")
finally:server.now=real_now
print("MATH336 FINAL CHECK: latest start 20:40, hard close 21:30, cutoff boundary verified; declaration and premium fields installed.",flush=True)

assert " (Saudi time)" not in (app/"public"/"exam.js").read_text(encoding="utf-8")
with server.connect() as c:
    assert c.execute("PRAGMA quick_check").fetchone()[0]=="ok"
assert all(server.professor_model_page(v).count(b'<section class="question">')==30 for v in range(1,16))
# Initialize only the new review database; do not modify official attempts.
assert len(server.REVIEW_PATH.rsplit('/',1)[1])>=24
assert 16<=len(server.REVIEW_PASSWORD.encode())<=40 and server.REVIEW_PASSWORD not in (server.ADMIN,server.PASSWORD)
review_context=server.REVIEW.set(True)
try:
    server.initialize_db()
    with server.connect() as db:assert db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
finally:server.REVIEW.reset(review_context)
assert server.REVIEW_DB not in (server.DB,server.PRACTICE_DB)
class ReadyHandler(server.Handler):
    def do_GET(self):
        if self.path=="/health":return self.send({"ok":True})
        path=self.path.split("?",1)[0]
        review=server.REVIEW_PATH
        if path in (review,review+"/",review+"/exam.js",review+"/api/window"):
            if not self.transport_ok():return
            if path.endswith("/api/window"):return self.send({"open":0,"close":0,"latestStart":0,"preview":True,"now":server.now()})
            if path.endswith("/exam.js"):
                js=(app/"public"/"exam.js").read_text(encoding="utf-8")
                js=js.replace("'/api/","'"+review+"/api/").replace("math336_resume:","math336_faculty_review:").replace("Local preview only","Faculty review - open at any time; 75 minutes per attempt")
                return self.send(js.encode(),mime="text/javascript; charset=utf-8")
            page=(app/"public"/"Interactive_Exam.html").read_text(encoding="utf-8")
            page=page.replace('src="/exam.js"','src="'+review+'/exam.js"').replace("<body>",'<body><div style="background:#155e63;color:white;text-align:center;padding:12px;font-weight:bold">FACULTY REVIEW ONLY · نسخة مستقلة لمراجعة الزملاء · Use fictitious names and IDs, not student data.</div>',1)
            page=page.replace("15 distinct models for the 15 registered students","15 examination models · faculty review").replace("Access is restricted to registered students. Digits only.","Choose any 3–15 digit review ID; no registration required.").replace("Each registered student receives a distinct model.","Review models are selected from the same 15-model bank.").replace("Up to 75 minutes &mdash; the timer ends no later than 21:30. Late starts receive the remaining time only.","75 minutes from the start of your attempt.").replace("The countdown starts when Question 1 is displayed and cannot continue past 21:30.","The countdown starts when Question 1 is displayed.").replace('id="proctorOpt" checked','id="proctorOpt"').replace("Click to reveal my registered absence rate","Attendance not applicable to faculty review").replace("Enter your university ID","Choose a fictitious numeric review ID")
            return self.send(page.encode(),mime="text/html; charset=utf-8")
        return super().do_GET()
    def do_POST(self):
        prefix=server.REVIEW_PATH+"/api/"
        if not self.path.startswith(prefix):return super().do_POST()
        suffix=self.path[len(prefix):]
        if suffix not in ("access","begin","save","submit","download/pdf","download/report"):
            return self.send({"error":"Not found"},404)
        tok=server.REVIEW.set(True)
        try:
            self.path="/api/"+suffix
            return super().do_POST()
        finally:server.REVIEW.reset(tok)
print("MATH336 FACULTY REVIEW READY: separate database, unrestricted review identities, 75-minute independent timer, separate report password.",flush=True)
import threading
threading.Thread(target=server.sweep,daemon=True).start()
print("MATH336 READY: authenticated archive, schedule, persistent database, 15 unique models and 450 question instances verified.",flush=True)
server.ThreadingHTTPServer((os.getenv("HOST","0.0.0.0"),int(os.getenv("PORT","8137"))),ReadyHandler).serve_forever()

