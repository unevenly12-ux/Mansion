"""Records index.html to mansion-project.mp4 at 1920x1080, 24 fps, with music."""
import math, pathlib, struct, subprocess, sys, time, wave
from playwright.sync_api import sync_playwright

W, H, FPS, FRAMES, SR = 1920, 1080, 24, 1212, 44100
PARTS = 20
# same "random" world in every job, or the scene would jump between parts
SEED = "(()=>{let s=12345;Math.random=()=>(s=(s*16807)%2147483647)/2147483647})()"
# move the petals to where they would be at the part's first frame
ADVANCE = """n=>{for(let j=0;j<n;j++){const t=j/24;petals.forEach((p,i)=>{p.position.y-=.006;p.position.x+=Math.sin(t+i)*.003;if(p.position.y<0)p.position.y=6.5})}}"""

def music():
    notes = [57,64,69,72,76,72,69,64,53,60,65,69,72,69,65,60]
    total = int(SR * FRAMES / FPS)
    a = [0.0] * total
    for i in range(int(total / SR / 0.45)):
        f = 440 * 2 ** ((notes[i % 16] + 12 - 69) / 12)
        s = int(i * 0.45 * SR)
        for n in range(min(int(SR * 1.8), total - s)):
            t = n / SR
            a[s+n] += (math.sin(2*math.pi*f*t) + .25*math.sin(4*math.pi*f*t)) * math.exp(-3*t) * min(1, 200*t) * .2
    with wave.open("music.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v * min(1, (total-i)/(2*SR)))) * 32767)) for i, v in enumerate(a)))

def page_for_recording():
    h = pathlib.Path("index.html").read_text(encoding="utf-8")
    for old, new in [("R.setAnimationLoop(now=>{", "window.__frame=(now=>{"),
                     ("LEN=4.5;let start=null;", "LEN=4.5;let start=0;"),
                     ("button{", "button{display:none;")]:
        assert old in h, old
        h = h.replace(old, new, 1)
    pathlib.Path("record.html").write_text(h, encoding="utf-8")

def render(part):
    first, last = FRAMES * part // PARTS, FRAMES * (part + 1) // PARTS
    page_for_recording()
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", f"part-{part:02d}.mp4"], stdin=subprocess.PIPE)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        page = browser.new_page(viewport={"width": W, "height": H})
        page.add_init_script(SEED)
        page.on("pageerror", lambda e: print("Page error:", e, flush=True))
        page.goto(pathlib.Path("record.html").resolve().as_uri(), timeout=300000)
        page.wait_for_function('typeof window.__frame === "function"', timeout=300000)
        page.wait_for_timeout(3000)
        page.evaluate(ADVANCE, first)
        start = time.time()
        for i in range(first, last):
            page.evaluate(f"__frame({i / FPS * 1000})")
            ff.stdin.write(page.screenshot(type="jpeg", quality=95, timeout=300000))
            if (i - first) % 10 == 0:
                print(f"frame {i-first}/{last-first}, {time.time()-start:.0f}s", flush=True)
        browser.close()
    ff.stdin.close()
    assert ff.wait() == 0, "ffmpeg failed"

def join():
    files = sorted(pathlib.Path(".").glob("part-*.mp4"))
    assert len(files) == PARTS, f"expected {PARTS} parts, got {len(files)}"
    pathlib.Path("list.txt").write_text("".join(f"file '{f.name}'\n" for f in files))
    music()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-i", "music.wav",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        "mansion-project.mp4"], check=True)

join() if sys.argv[1] == "join" else render(int(sys.argv[1]))
