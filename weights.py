import subprocess as sp, pathlib as p, concurrent.futures as cf


def fetch(item):
    d, f = item
    dest = p.Path("models", d, f)
    dest.parent.mkdir(exist_ok=True)
    if dest.exists():
        return
    org = "Qwen" if d.startswith("Qwen") else "BAAI"
    for host in ["www.modelscope.cn", "hf-mirror.com", "huggingface.co"]:
        url = (
            f"https://{host}/{org}/{d}/resolve/main/{f}"
            if "modelscope" not in host
            else f"https://{host}/models/{org}/{d}/resolve/master/{f}"
        )
        if not sp.call(
            [
                "curl.exe",
                "--connect-timeout",
                "12",
                "--speed-limit",
                "1000",
                "--speed-time",
                "30",
                "-fsSL",
                url,
                "-o",
                str(dest) + ".part",
            ]
        ):
            tmp = p.Path(str(dest) + ".part")
            if f.endswith("safetensors") and tmp.stat().st_size < 90000000:
                continue
            tmp.replace(dest)
            print(dest, dest.stat().st_size, flush=True)
            return
    print("failed", item)


if __name__ == "__main__":
    with cf.ThreadPoolExecutor(8) as ex:
        list(
            ex.map(
                fetch,
                [
                    (d, f)
                    for d in ["bge-small-zh-v1.5", "bge-reranker-base"]
                    for f in [
                        "config.json",
                        "tokenizer.json",
                        "tokenizer_config.json",
                        "special_tokens_map.json",
                        "model.safetensors",
                        "vocab.txt" if "small" in d else "sentencepiece.bpe.model",
                    ]
                ],
            )
        )
