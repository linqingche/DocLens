from weights import fetch, cf

with cf.ThreadPoolExecutor(6) as ex:
    list(
        ex.map(
            fetch,
            [
                ("Qwen2.5-1.5B-Instruct", f)
                for f in [
                    "config.json",
                    "generation_config.json",
                    "tokenizer.json",
                    "tokenizer_config.json",
                    "model.safetensors",
                    "vocab.json",
                    "merges.txt",
                ]
            ],
        )
    )
