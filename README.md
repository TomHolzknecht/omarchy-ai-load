# Loaded Models

A small Omarchy bar widget that answers one question: **which AI models are loaded right now, where do they come from, and how much memory do they use?**

![The card with a model split across GPU and CPU, an embedding model, and a Voxtype model on the CPU](preview.png)

Click the chip icon to see each loaded model, the program that holds it, and whether it runs on the **GPU**, the **CPU** or is split across both (**GPU + CPU**), with the memory it uses. A bar on top splits GPU memory into models, everything else, and free.

It is small on purpose: no graphs, no settings, and it never loads or unloads anything.

## What it finds

| Program | What is shown |
| --- | --- |
| Voxtype | Models in its GGUF workers, such as Parakeet and Cohere, on GPU or CPU |
| LM Studio | Loaded language models: GPU, CPU or split |
| Ollama | Loaded models with their GPU and CPU share, as Ollama reports them |
| llama.cpp | Any running `llama-server` started with `--model` |
| Python programs on the GPU, such as ComfyUI or vLLM | Process name and GPU memory, from 200 MB |

It reads only while the card is open, every two seconds. Closed, it starts no processes.

## Requirements

- Omarchy with shell plugin support, and `python3` (standard library only)
- An NVIDIA GPU with `nvidia-smi`. AMD and Intel GPUs are not supported yet, so placement would be wrong there.
- Optional: Voxtype, LM Studio, Ollama, llama.cpp

## Install

```sh
omarchy plugin add https://github.com/TomHolzknecht/omarchy-ai-load
omarchy plugin enable io.github.tomholzknecht.loaded-models
```

It works on horizontal and vertical bars. Move it, for example next to the tray:

```sh
omarchy bar move io.github.tomholzknecht.loaded-models --after omarchy.tray
```

## Remove

```sh
omarchy plugin remove io.github.tomholzknecht.loaded-models
```

## How it works

`models.py` reads the running processes in `/proc`, asks `nvidia-smi` for GPU memory per process, and runs `lms ps --json` if LM Studio is already running. If Ollama is running, it asks Ollama on your own computer (`127.0.0.1:11434`) which models are loaded. It changes nothing and sends nothing anywhere else. Command lines can contain API keys, so it picks out only the model options and never prints the rest.

For `llama-server`, placement comes from comparing the model's file size with the GPU memory its process holds.

## Limits

- Small LM Studio models, such as embedding models, show as "GPU or CPU unclear": LM Studio does not report where they run.
- Whisper models that Voxtype runs on the CPU are not listed.
- Ollama on another port or computer shows without model names or not at all.
- Only the first GPU's total is shown.
- Tested on one machine: RTX 3060, Voxtype 1.3.2 and LM Studio.

## Languages

The card follows the language set in Omarchy. 49 languages are included, and any other shows English. The translations were written with AI help and checked on screen for layout, but not by native speakers, so corrections are welcome: each language is one small JSON file in `i18n/`.

## Tests

```sh
python3 -m unittest discover tests
```

## License

MIT
