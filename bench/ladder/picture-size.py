"""Does Qwen read large screenshots better when it gets more tokens per picture? (#859, the rule is from Dec 23 2026)

    python3 bench/remote/vast.py run --tier 4060ti ... --ladder bench/ladder/picture-size.py

Made-up screens with 20 known values each in 11 to 14 px text, 1920x1080 and 2560x1440, three different ones of each. They
are shrunk to 1568 px first, as the panel does before it sends a picture. The question goes through mentat's own model call,
behind a chat of about 14,000 tokens. Arms: at most 512 tokens (today), 1024, and 1408 (all of a 1568 px picture).
- First a probe of each arm without answers: seconds to read a picture, tokens, free GPU memory. Too slow ends an arm there.
- An arm wins with at least 18 of 120 values (15 points) more than today over both screens, at most 5 seconds more to read a
  picture (median), at least 1 GB of GPU memory free, and four pictures in one chat still read. The first that wins is the
  smallest: stop. 1408 isn't tried if 1024 is already too slow.
- Keep 512: no arm wins, or today already reads more than 102 of 120. An arm ends once the runs left can't save it.
- Memory counts against an arm only if it also takes over 100 MB more than today: under 1 GB in every arm isn't the size's doing.
The minimum stays 512 in every arm. The probe checks that a 300 px panel still gets today's tokens, so it needs no other run.
Qwen reads pictures on the processor (`vision_cpu` in model_sources.json), so the seconds depend on it: the verdict names it,
and a box with under 6 usable cores is refused.
"""
import json
import os
import random
import re
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"512": {}, "1024": {}, "1408": {}}  # the most tokens a picture gets; set in the server's preset, see serve()
LEAST = {"512": 400, "1024": 900, "1408": 1200}  # fewer than this: the size didn't reach the model
HOURS = 2.5
SCREENS = {"1080p": (1920, 1080), "1440p": (2560, 1440)}
SEEDS = (1, 2, 3)
FACTS = 20
MORE, SLOWER, FREE_MB = 18, 5, 1024  # 18 of 120 values = 15 points
RUNS = [(screen, seed) for seed in SEEDS for screen in SCREENS]


# ---------------------------------------------------------------- the rule

def total(rows):
    return sum(r["right"] for r in rows)


def seconds(rows):
    return statistics.median(r["read_s"] for r in rows)


def heavy(today, got):
    """Why this arm can't be used, whatever it reads."""
    if (more := seconds(got) - seconds(today)) > SLOWER:
        return f"{more:.1f} s slower"
    free, before = (min(r["free_mb"] for r in rows) for rows in (got, today))
    if free < FREE_MB and free < before - 100:
        return f"only {free} MB free"
    if got[0]["panel"] != today[0]["panel"]:
        return "small pictures change too"
    return ""


def step(rows):
    every = {arm: [r for r in rows if r["arm"] == arm] for arm in ARMS}
    by = {arm: [r for r in got if r["task"] in SCREENS] for arm, got in every.items()}
    says = f"{rows[0]['cpu']}" if rows else ""
    for arm, got in every.items():
        if got:
            says += (f"; {arm}: " + "+".join(str(total([r for r in by[arm] if r["task"] == s])) for s in SCREENS) + f" of {FACTS * len(by[arm])}, "
                     f"{seconds(got):.1f} s, {got[0]['tokens']} tok, {min(r['free_mb'] for r in got)} MB free")
            says += f", {cut} cut off" if (cut := sum(r["cut"] for r in got)) else ""
    for arm in ("512", "1024"):  # before any answer: is it affordable at all?
        if not every[arm]:
            return arm, "probe", 1
    if why := heavy(every["512"], every["1024"]):
        return f"Keep 512: 1024 is out, {why}. {says}"
    today = by["512"]
    if len(today) < len(RUNS):
        return ("512", *RUNS[len(today)])
    if total(today) + MORE > FACTS * len(RUNS):
        return f"Keep 512: it reads too much already to gain {MORE}. {says}"
    lost = []
    for arm in ("1024", "1408"):
        if not every[arm]:
            return arm, "probe", 1
        if why := heavy(every["512"], every[arm]):
            return f"Keep 512: {', '.join([*lost, f'{arm} is out, {why}'])}. {says}"
        got = by[arm]
        if total(got) + FACTS * (len(RUNS) - len(got)) < total(today) + MORE:
            lost.append(f"{arm} gains too little")
            continue
        if len(got) < len(RUNS):
            return (arm, *RUNS[len(got)])
        four = [r for r in every[arm] if r["task"] == "four"]
        if not four:
            return arm, "four", 1
        if four[0]["right"] / 80 >= total(got) / 120 - 0.15:
            return f"Take {arm}, four in a chat {four[0]['right']} of 80. {says}"
        lost.append(f"{arm} loses four in a chat, {four[0]['right']} of 80")
    return f"Keep 512: {', '.join(lost)}. {says}"


def cores():
    """Processor cores this container may really use. os.cpu_count() names the whole host's."""
    n = len(os.sched_getaffinity(0))
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        return n if quota == "max" else max(1, min(n, int(quota) // int(period)))
    except (OSError, ValueError):
        pass
    try:
        quota, period = (int(Path(f"/sys/fs/cgroup/cpu/cpu.cfs_{x}_us").read_text()) for x in ("quota", "period"))
        return n if quota <= 0 else max(1, min(n, quota // period))
    except (OSError, ValueError):
        return n


def check():
    if "image-max-tokens" not in Path("src/mentat/engine.py").read_text():
        raise ValueError("start it in a checkout whose engine.py sets image-max-tokens")
    if cores() < 6:
        raise ValueError(f"this box may use only {cores()} processor cores, no PC with a 16 GB card is that small")


def run(arm, task, seed, env, folder):
    me = ["uv", "run", "-q", "--with", "pillow==12.0.0", "python", "bench/ladder/picture-size.py", arm, task, str(seed), str(folder)]
    code = "over 20 minutes"
    with (folder / "run.log").open("w") as log:
        p = subprocess.Popen(me, env=env, stdout=log, stderr=log, start_new_session=True)
        try:
            code = p.wait(timeout=1200)
        except subprocess.TimeoutExpired:
            pass
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
    try:
        row = json.loads((folder / "row.json").read_text())
    except (OSError, ValueError):
        row = {"end": f"no answer, {code}: {(folder / 'run.log').read_text(errors='replace')[-200:].strip()}"}
    (folder / "summary.json").write_text(json.dumps(row))  # the box's watchdog reads it as progress
    return row


# ---------------------------------------------------------------- one run, in mentat's own Python

LABELS = ("Retry delay|Build target|Cache size|Last sync|Open files|Worker pool|Queue depth|Session token|Upload limit|Log level|Disk quota|"
          "Region code|Schema tag|Release branch|Idle timeout|Error budget|Peak memory|Batch count|Main port|Backup host|Review owner|"
          "Invoice total|Order number|Ship date|Node version|Test shard|Merge window|Feature flag|Proxy path|Lock file|Heap usage|"
          "Thread count|Page latency|Alert channel|Color profile|Font scale|Ticket number|Audit trail|Sample rate|Mirror site").split("|")
WORDS = "amber basin cedar delta ember fjord gravel harbor indigo juniper kelp lumen maple nectar onyx pebble quartz ridge sable tundra".split()


def value(rng):
    word, other = rng.sample(WORDS, 2)
    return rng.choice([
        f"{rng.randint(1, 9)},{rng.randint(100, 999)} ms", f"${rng.randint(100, 999)}.{rng.randint(10, 99)}", f"{word}-{other}-{rng.randint(10, 99)}",
        f"{rng.randint(10, 23)}:{rng.randint(10, 59)}:{rng.randint(10, 59)}", f"{rng.randint(10, 99)}.{rng.randint(1, 9)}%",
        f"{rng.randrange(16 ** 7, 16 ** 8):08x}", f"src/{word}/{other}.py", f"v{rng.randint(1, 9)}.{rng.randint(10, 40)}.{rng.randint(100, 999)}",
        f"{word}.{other}:{rng.randint(3000, 9999)}"])


def draw(size, seed):
    """A dark window of 40 labelled values in four panels, 11, 12, 13 and 14 px. Returns the picture and the 20 values asked for."""
    from PIL import Image, ImageDraw, ImageFont
    rng = random.Random(f"{size}-{seed}")
    w, h = size
    im = Image.new("RGB", size, "#1e1e1e")
    d = ImageDraw.Draw(im)
    labels = rng.sample(LABELS, 40)
    shown = {label: value(rng) for label in labels}
    asked = []
    for i, px in enumerate((11, 12, 13, 14)):
        font = ImageFont.load_default(px)  # Pillow's own typeface, the same on every machine
        x, y, pw, ph = 40 + (i % 2) * (w // 2), 50 + (i // 2) * (h // 2), w // 2 - 80, h // 2 - 80
        d.rectangle((x, y, x + pw, y + ph), fill="#252526", outline="#3c3c3c")
        d.text((x + 16, y + 12), f"{rng.choice(WORDS).title()} settings", font=font, fill="#ffffff")
        mine = labels[i * 10:i * 10 + 10]
        for n, label in enumerate(mine):
            at = y + 44 + n * (ph - 60) // 10
            d.text((x + 16, at), label, font=font, fill="#9d9d9d")
            d.text((x + 16 + rng.randint(150, 260), at), shown[label], font=font, fill="#cccccc")
        asked += rng.sample(mine, FACTS // 4)
    k = 1568 / max(size)  # MAX_SIDE in the panel's fitImage
    return im.resize((round(w * k), round(h * k)), Image.Resampling.BILINEAR), {label: shown[label] for label in asked}


def b64(im):
    import base64
    import io
    out = io.BytesIO()
    im.save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def right(text, facts):
    said = dict(re.findall(r'"([^"]+)"\s*:\s*"([^"]*)"', text))  # also from JSON that is nested by panel or not closed
    return sum(" ".join(said.get(label, "").split()) == want for label, want in facts.items())


def serve(most):
    """mentat's own server, with this arm's maximum in its preset. Restarted only when the size changes."""
    from mentat import engine, llamacpp
    made, few = engine.preset, cores() < (os.cpu_count() or 1)

    def preset(*a):  # a box that may use only part of its processor: don't start more threads than that, in any arm
        text = re.sub(r"(?m)^image-max-tokens = \d+$", f"image-max-tokens = {most}", made(*a))
        return text.replace("parallel = 1\n", f"parallel = 1\nthreads = {cores()}\n") if few else text

    engine.preset = preset
    ini = engine.DIR / "models.ini"
    if llamacpp.running() and ini.exists() and f"image-max-tokens = {most}\n" in ini.read_text() and ("\nthreads = " in ini.read_text()) == few:
        return
    engine.stop()
    engine.start(60)


def ask(messages, most, **options):
    from mentat import llm
    began = time.monotonic()
    said = llm.chat(llm.body(MODEL, messages, 32768, options=llm.chat_options(32768, num_predict=most, **options)), 900)
    return said, time.monotonic() - began


def free_mb():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True)
    return int(out.stdout.split()[0])


def chat_before(seed):
    """About 14,000 tokens of earlier chat, different for each run so that no run gains from the one before."""
    rng = random.Random(seed)
    text = "\n".join(f"{n}. " + " ".join(rng.choices(WORDS, k=12)) for n in range(560))
    return [{"role": "user", "content": f"Keep these notes for later:\n{text}"}, {"role": "assistant", "content": "Noted."}]


def read(chat, words, im):
    """Send the picture, one token back: seconds, the picture's tokens, and tokens taken from the cache."""
    plain, _ = ask([*chat, {"role": "user", "content": words}], 1)
    chat.append({"role": "user", "content": words, "images": [b64(im)]})
    first, took = ask(chat, 1)
    return took, first["prompt_eval_count"] - plain["prompt_eval_count"], first["cached_count"]


def main(arm, task, seed, folder):
    import threading

    from PIL import Image
    serve(int(arm))
    if task in SCREENS:
        screens = [draw(SCREENS[task], seed)]
    else:  # pictures that no scored run uses
        screens = [draw(size, 10 + n) for n in (1, 2) for size in SCREENS.values()]
    chat = chat_before(f"{task}-{seed}-{arm}")
    ask([{"role": "user", "content": "Reply with OK."}], 1)  # loads the model
    warm, _ = ask(chat[:1], 1)  # reads the chat, so it doesn't count below
    free, done = [free_mb()], threading.Event()

    def look():
        while not done.wait(1):
            free.append(free_mb())

    watch = threading.Thread(target=look)
    watch.start()
    got, cut, panel, reads, tokens, cached, replies = 0, 0, 0, [], [], [], []
    try:
        for n, (im, facts) in enumerate(screens):
            im.save(Path(folder) / f"screen-{n}.png")
            words = ("Here is a new screenshot. Read the value shown next to each of these labels in it: " + ", ".join(facts)
                     + ". Reply with one JSON object from label to value, each value exactly as shown.")
            took, size, old = read(chat, words, im)  # the answer below finds the picture in the cache
            reads.append(took)
            tokens.append(size)
            cached.append(old)
            if task == "probe":
                chat = chat[:2]
                continue
            reply, _ = ask(chat, 8000)
            if reply.get("done_reason") == "length":  # thought until the limit: that says nothing about the picture
                cut += 1
                reply, _ = ask(chat, 8000, seed=seed + 1000)
            text = reply["message"].get("content") or ""
            replies.append({"asked": facts, "said": text, "thinking": reply["message"].get("thinking")})
            chat.append({"role": "assistant", "content": text})
            got += right(text, facts)
        if task == "probe":
            _, panel, _ = read(chat, "What is this?", Image.new("RGB", (300, 800), "#1e1e1e"))
    finally:
        done.set()
        watch.join()
    (Path(folder) / "replies.json").write_text(json.dumps(replies, indent=1))
    model = re.search(r"model name\s*: (.+)", Path("/proc/cpuinfo").read_text())
    facts = {"reads": reads, "tokens": tokens, "cached": cached, "chat": warm["prompt_eval_count"]}
    end = "done"
    if min(tokens) < LEAST[arm] or max(tokens) > int(arm) + 16:
        end = f"size not applied, {tokens} tokens"
    elif task != "four" and min(cached) < warm["prompt_eval_count"] - 1100:  # a checkpoint can lie two batches back
        end = f"the chat was read again, {min(cached)} of {warm['prompt_eval_count']} cached"
    read_s = round(statistics.median(reads), 1)
    row = {"end": end, "right": got, "pass": got > 0 or task == "probe", "read_s": read_s, "wall_s": f"{got} right, read {read_s}", "cut": cut,
           "panel": panel, "free_mb": min(free), "cpu": f"{model[1] if model else 'unknown processor'}, {cores()} threads", "all": facts}
    (Path(folder) / "row.json").write_text(json.dumps({**row, "tokens": max(tokens)}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4])
