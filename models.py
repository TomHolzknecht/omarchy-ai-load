#!/usr/bin/python3
"""Prints the loaded AI models as JSON: Voxtype workers, LM Studio, Ollama and llama.cpp models, Python programs on the GPU.

Only reads and changes nothing. Command lines can hold API keys,
so only the model options are taken from them and nothing else is printed.
"""
import json, os, subprocess, urllib.request
from pathlib import Path

LMS = Path.home() / ".lmstudio/bin/lms"
MIB = 1024 * 1024


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=4).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def ollama_models():
    """Its command lines name models only by checksum, so its own API is asked."""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:11434/api/ps", timeout=2) as reply:
            return [{"app": "Ollama", "name": str(m.get("name") or "?")[:80],
                     "vram": int(m.get("size_vram") or 0) // MIB,
                     "ram": max(0, int(m.get("size") or 0) - int(m.get("size_vram") or 0)) // MIB}
                    for m in json.loads(reply.read(MIB))["models"][:20]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def processes():
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            args = (entry / "cmdline").read_bytes().decode(errors="replace").split("\0")
        except OSError:
            continue
        if args and args[0]:  # empty for a process that has already ended
            yield int(entry.name), args


def option(args, name):
    return args[args.index(name) + 1] if name in args[:-1] else ""


def ram(pid):
    """Includes what the system has moved to swap."""
    try:
        lines = Path(f"/proc/{pid}/status").read_text().splitlines()
        return sum(int(line.split()[1]) for line in lines if line.startswith(("VmRSS:", "VmSwap:"))) // 1024
    except (OSError, ValueError):
        return 0


def size(path):
    try:
        return os.path.getsize(path) if path else 0
    except OSError:
        return 0


def place(vram, model_bytes):
    """A CPU-only LM Studio model still holds about 230 MiB of GPU memory."""
    need = model_bytes / MIB
    if need < 600:
        return "unknown" if vram else "cpu"  # too small to tell apart from that overhead
    if vram >= need * 0.9:
        return "gpu"
    return "cpu" if vram < 350 else "split"


def main():
    gpu = None
    fields = run("nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits").strip().splitlines()
    if fields:
        try:
            used, total = (int(x) for x in fields[0].split(","))
            gpu = {"used": used, "total": total}
        except ValueError:
            pass
    vram = {}
    for line in run("nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits").splitlines():
        try:
            pid, mib = (int(x) for x in line.split(","))
            vram[pid] = mib
        except ValueError:
            pass

    models, servers, seen, studio, ollama = [], [], set(), False, False

    def add(app, name, where, pid):
        seen.add(pid)
        models.append({"app": app[:40], "name": name[:80], "where": where,
                       "vram": vram.get(pid, 0), "ram": ram(pid) if pid else 0})

    procs = list(processes())
    for pid, args in procs:
        exe = os.path.basename(args[0])
        if exe.startswith("voxtype-gguf-worker"):
            try:
                config = json.loads(option(args, "--config-json"))
            except ValueError:
                config = {}
            path = str(config.get("model") or option(args, "--engine"))
            where = {"cpu": "cpu", "vulkan": "gpu"}.get(config.get("gguf_backend")) or ("gpu" if vram.get(pid) else "cpu")
            add("Voxtype", os.path.basename(path).removesuffix(".gguf"), where, pid)
        elif exe.startswith("voxtype") and vram.get(pid, 0) > 200:
            add("Voxtype", "Whisper", "gpu", pid)
        elif exe == "llama-server":
            path = option(args, "--model")
            servers.append({"pid": pid, "path": path, "size": size(path) + size(option(args, "--mmproj")),
                            "studio": "/.lmstudio/" in args[0],
                            "app": "Ollama" if "/ollama/" in args[0] else "llama.cpp"})
        elif exe == "lm-studio" or exe.startswith("lm-studio."):
            studio = True
        elif exe == "ollama":
            ollama = True

    # Asked only while LM Studio runs, because the command could start it.
    listed = []
    if studio and LMS.exists():
        try:
            listed = json.loads(run(str(LMS), "ps", "--json") or "[]")
        except ValueError:
            pass
    for item in listed[:20] if isinstance(listed, list) else []:
        name = str(item.get("displayName") or item.get("identifier") or "?")
        expected = int(item.get("sizeBytes") or 0)
        candidates = [s for s in servers if s["studio"] and s["pid"] not in seen
                      and abs(s["size"] - expected) <= expected * 0.02]
        if candidates:
            server = candidates[0]
            add("LM Studio", name, place(vram.get(server["pid"], 0), server["size"]), server["pid"])
        else:
            # Embedding models run in a helper that does not name its model.
            models.append({"app": "LM Studio", "name": name[:80], "where": "unknown",
                           "vram": 0, "ram": 0})
    answer = ollama_models() if ollama else None
    for model in answer or []:
        model["where"] = "cpu" if not model["vram"] else "split" if model["ram"] else "gpu"
        models.append(model)
    for server in servers:
        if server["app"] == "Ollama" and answer is not None:
            continue
        if server["pid"] not in seen:
            name = os.path.basename(server["path"]).removesuffix(".gguf")
            add("LM Studio" if server["studio"] else server["app"], "" if name.startswith("sha256-") else name or "?",
                place(vram.get(server["pid"], 0), server["size"]), server["pid"])
    unclear = [m for m in models if m["where"] == "unknown" and not m["vram"]]
    names = {pid: os.path.basename(args[0].split(" ")[0]) for pid, args in procs}
    for pid, mib in vram.items():
        if pid not in seen and mib >= 200:
            if names.get(pid) == "node" and unclear:
                if len(unclear) == 1:
                    unclear[0]["vram"] += mib
            elif names.get(pid, "").startswith("python"):  # such as ComfyUI or vLLM; browsers and the like are not models
                add(names[pid], "", "gpu", pid)

    order = {"gpu": 0, "split": 1, "unknown": 2, "cpu": 3}
    models.sort(key=lambda m: (order[m["where"]], -m["vram"], m["name"]))
    print(json.dumps({"gpu": gpu, "models": models[:20]}))


if __name__ == "__main__":
    main()
