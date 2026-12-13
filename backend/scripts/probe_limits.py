"""Fire tiny Gemini calls back-to-back until the first 429, to find the per-minute limit.
Usage: run.bat scripts/probe_limits.py [max_calls]. Each call is ~10 tokens; uses that many calls of the daily quota."""
import os, sys, time, re
from dotenv import load_dotenv
from google import genai
from google.genai import types
from kvoice.core import config

load_dotenv(config.ROOT.parent / ".env")
model = config.load()["gemini"]["model"]
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
t0, ok = time.time(), 0
for i in range(n):
    s = time.time()
    try:
        client.models.generate_content(model=model, contents="Say OK", config=types.GenerateContentConfig(max_output_tokens=5))
        ok += 1
        print(f"{i+1:3d} ok   {time.time()-s:.2f}s  t+{time.time()-t0:.0f}s", flush=True)
    except Exception as e:
        msg = str(e)
        print(f"{i+1:3d} FAIL t+{time.time()-t0:.0f}s")
        for k in ("quotaId", "quotaValue", "quotaMetric", "retryDelay"):
            print("   ", k, re.findall(rf"'{k}': '([^']*)'", msg)[:3])
        print("   ", msg[:300].replace(os.environ["GEMINI_API_KEY"], "***"))
        break
print(f"{ok} calls succeeded in {time.time()-t0:.0f}s")
