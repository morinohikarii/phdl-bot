import json, os, tarfile, urllib.request, sys

REPO = "aiogram/telegram-bot-api"
TAG = "latest"
OUT = "/tmp/telegram-bot-api"
os.makedirs("/tmp/tgapi-layers", exist_ok=True)

def get(url, headers=None, token=None):
    h = dict(headers or {})
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=h)
    return urllib.request.urlopen(req, timeout=300)

# 1. token
tok = json.loads(get(f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{REPO}:pull").read())["token"]
print("token OK", flush=True)

# 2. manifest for tag "latest" — may be an OCI index / manifest list
man = json.loads(get(f"https://registry-1.docker.io/v2/{REPO}/manifests/{TAG}",
    {"Accept": "application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json"}, tok).read())
print("top-level mediaType:", man.get("mediaType"), "keys:", sorted(man.keys()), flush=True)

if "manifests" in man:
    cands = [m for m in man["manifests"]
             if m.get("platform", {}).get("os") == "linux"
             and m.get("platform", {}).get("architecture") == "amd64"]
    if not cands:
        print("no linux/amd64 manifest in index; entries:", [(m.get("platform"), m.get("digest")) for m in man["manifests"]], flush=True)
        sys.exit(1)
    digest = cands[0]["digest"]
    print("picked linux/amd64 manifest:", digest, flush=True)
    man = json.loads(get(f"https://registry-1.docker.io/v2/{REPO}/manifests/{digest}",
        {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}, tok).read())
    print("inner mediaType:", man.get("mediaType"), "layers:", len(man.get("layers", [])), flush=True)

layers = man.get("layers", [])
if not layers:
    print("ERROR: no layers in manifest:", json.dumps(man)[:500], flush=True)
    sys.exit(1)

for i, layer in enumerate(layers):
    d = layer["digest"].replace(":", "_")
    path = f"/tmp/tgapi-layers/{d}.tar"
    done = os.path.exists(path) and os.path.getsize(path) == layer["size"]
    if not done:
        # resumable download: keep partial file, use Range on retry
        have = os.path.getsize(path) if os.path.exists(path) else 0
        for attempt in range(1, 4):
            try:
                print(f"downloading layer {i+1}/{len(layers)} ({layer['size']} bytes, have {have}, attempt {attempt})...", flush=True)
                headers = {"Range": f"bytes={have}-"} if have else None
                with get(f"https://registry-1.docker.io/v2/{REPO}/blobs/{layer['digest']}", headers=headers, token=tok) as r:
                    if have and r.status == 200:
                        # server ignored Range: restart from scratch
                        print("  server ignored Range, restarting download", flush=True)
                        have = 0
                    mode = "ab" if have else "wb"
                    with open(path, mode) as f:
                        while True:
                            chunk = r.read(1 << 20)
                            if not chunk:
                                break
                            f.write(chunk)
                            have += len(chunk)
                print("  saved", os.path.getsize(path), flush=True)
                break
            except Exception as e:
                print(f"  attempt {attempt} failed after {have} bytes: {type(e).__name__}: {e}", flush=True)
                if attempt == 3:
                    raise
        if os.path.getsize(path) != layer["size"]:
            print(f"  WARNING: layer size mismatch: got {os.path.getsize(path)}, expected {layer['size']}", flush=True)
    try:
        with tarfile.open(path) as tf:
            for m in tf.getmembers():
                if m.name.endswith("telegram-bot-api") and m.isfile():
                    print("FOUND binary in layer", i+1, ":", m.name, m.size, flush=True)
                    tf.extract(m, "/tmp/tgapi-layers")
                    src = os.path.join("/tmp/tgapi-layers", m.name)
                    os.rename(src, OUT)
                    os.chmod(OUT, 0o755)
                    print("BINARY SAVED:", OUT, os.path.getsize(OUT), flush=True)
                    sys.exit(0)
    except tarfile.ReadError:
        print(f"layer {i+1}: not a tar (maybe zstd/gzip?) - skipping", flush=True)
print("binary NOT found in any layer", flush=True)
sys.exit(1)
