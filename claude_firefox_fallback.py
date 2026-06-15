#!/usr/bin/env python3
"""Claude.ai CLI — Firefox cookie fallback. No saved tokens, scans profiles each call."""

import os, sys, json, time, argparse, sqlite3, shutil, uuid
from pathlib import Path

HOME = Path.home()
BASE = "https://claude.ai"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_Q = False

def fail(c,r): print(json.dumps({"ok":False,"err":c,"msg":r},ensure_ascii=False)); sys.exit(1)
def log(m): print(m,file=sys.stderr,flush=True)
def info(m):
    if not _Q and sys.stderr.isatty(): print(f"[claude] {m}",file=sys.stderr)

def scan_profiles():
    """Scan all Firefox profiles for Claude sessions."""
    import httpx
    sessions = []; seen = set()
    for ud in Path("/mnt/c/Users").iterdir():
        if not ud.is_dir(): continue
        fp = ud / "AppData/Roaming/Mozilla/Firefox/Profiles"
        if not fp.exists(): continue
        for p in fp.iterdir():
            if not (p / "cookies.sqlite").exists(): continue
            try:
                t = Path(f"/tmp/cc_{os.getpid()}.sqlite")
                shutil.copy2(str(p/"cookies.sqlite"),str(t))
                c = sqlite3.connect(str(t)); cur = c.cursor()
                cur.execute("SELECT name,value FROM moz_cookies WHERE host LIKE '%claude%'")
                ck = {n:v.strip('"') for n,v in cur.fetchall()}
                c.close(); t.unlink(missing_ok=True)
                if "sessionKey" not in ck: continue
                cks = "; ".join(f"{n}={v}" for n,v in ck.items())
                r = httpx.get(f"{BASE}/api/organizations",
                    headers={"cookie":cks,"user-agent":UA,"accept":"application/json"})
                if r.status_code==200:
                    oid = r.json()[0]["uuid"]
                    if oid not in seen:
                        seen.add(oid)
                        sessions.append({"org_id":oid,"name":r.json()[0].get("name","?"),
                            "cookie_string":cks,"profile":p.name})
            except: pass
    return sessions

def claude_chat(prompt, auth=None):
    import httpx
    oid = auth["org_id"]; cks = auth["cookie_string"]
    h = {"cookie":cks,"user-agent":UA,"content-type":"application/json","origin":BASE,"referer":f"{BASE}/"}
    r = httpx.post(f"{BASE}/api/organizations/{oid}/chat_conversations",
        headers={**h,"accept":"application/json"},
        json={"uuid":str(uuid.uuid4()),"name":prompt[:50].split("\n")[0].strip()},timeout=15)
    if r.status_code not in (200,201): raise Exception(f"Create: {r.status_code}")
    cuuid = r.json()["uuid"]
    log("[CLAUDE:LOADING]")
    r = httpx.post(f"{BASE}/api/organizations/{oid}/chat_conversations/{cuuid}/completion",
        headers={**h,"accept":"text/event-stream"},
        json={"prompt":prompt,"timezone":"Asia/Hong_Kong"},timeout=300)
    if r.status_code != 200: raise Exception(f"API {r.status_code}")
    t = ""
    for line in r.iter_lines():
        if line and line.startswith("data: "):
            try:
                d = json.loads(line[6:].strip())
                if d.get("type")=="completion": t += d.get("completion","")
            except: pass
    return t.strip()

def main():
    global _Q
    p = argparse.ArgumentParser(description="Claude Web CLI (Firefox fallback)")
    p.add_argument("prompt",nargs="*"); p.add_argument("-p","--prompt-flag")
    p.add_argument("-o","--output"); p.add_argument("--json",action="store_true")
    p.add_argument("-q","--quiet",action="store_true")
    args = p.parse_args()
    if args.quiet: _Q = True
    
    prompt = args.prompt_flag or (" ".join(args.prompt) if args.prompt else None)
    if not prompt and not sys.stdin.isatty(): prompt = sys.stdin.read().strip()
    if not prompt: p.print_help(); sys.exit(1)
    
    sessions = scan_profiles()
    if not sessions: fail("no-auth","No Claude sessions. Log into claude.ai in Firefox.")
    info(f"Using: {sessions[0]['name']}")
    
    try:
        text = claude_chat(prompt, auth=sessions[0])
        log("[CLAUDE:DONE]")
        if args.output:
            op = Path(args.output); op.write_text(text,encoding="utf-8")
            print(json.dumps({"f":str(op),"s":op.stat().st_size,"b":text.count("```")//2},ensure_ascii=False))
        elif args.json:
            print(json.dumps({"ok":True,"text":text},ensure_ascii=False))
        else:
            print(text)
    except Exception as e:
        fail("error",str(e))

if __name__=="__main__":
    try: main()
    except SystemExit: raise
    except Exception as e: fail("error",str(e))
