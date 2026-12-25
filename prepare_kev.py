"""Install only verified Qwen tensors in a private, offline Kev cache."""

import argparse
import hashlib
import json
import shutil
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent / ".kev"
# Git revisions pinned by Kev 1.0, LFS SHA-256 values from the original Qwen files.
MODELS = {
    "kev-0.8b": (
        "0.8",
        "dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68",
        ["c2b1e5a17d9c1e27685d92ed9b382911ebb99955ecd89052d1721241adfbab6c"],
    ),
    "kev-4b": (
        "4",
        "1001bb4d826a52d1f399e183466143f4da7b741b",
        [
            "df547074dce70532a0493e5433152bd17a65efb89088cfabc2e7e2371a93d712",
            "590fbaac095dd31db886c322d9d2f7df47777966391acf306ddddc3e4e3a15ef",
        ],
    ),
}


def install(model, archive):
    size, revision, hashes = MODELS[model]
    adapter = ROOT / "weights" / model
    if not (adapter / "head.pt").is_file():
        raise FileNotFoundError(
            "Extract the official Kev release in .kev/weights first."
        )
    dest = ROOT / "hub" / f"models--Qwen--Qwen3.5-{size}B-Base" / "snapshots" / revision
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise FileExistsError(dest)
    expected = {
        f"model.safetensors-{n:05}-of-{len(hashes):05}.safetensors": value
        for n, value in enumerate(hashes, 1)
    }
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        names = set()
        with tarfile.open(archive, "r|gz", bufsize=1024**2) as tar:
            for member in tar:
                name = Path(member.name).name
                if name not in {
                    *expected,
                    "config.json",
                    "model.safetensors.index.json",
                }:
                    continue
                limit = 6_000_000_000 if name in expected else 2_000_000
                if name in names or not member.isfile() or not 0 < member.size <= limit:
                    raise ValueError(f"Unexpected member {name}")
                names.add(name)
                sha = hashlib.sha256()
                with tar.extractfile(member) as src, (folder / name).open("xb") as out:
                    while chunk := src.read(4 * 1024**2):
                        sha.update(chunk)
                        out.write(chunk)
                if name in expected:
                    if sha.hexdigest() != expected[name]:
                        raise ValueError(
                            f"Invalid SHA-256 for {name}: {sha.hexdigest()}"
                        )
                    print(model, name, sha.hexdigest(), "OK", flush=True)
        if set(expected) - names:
            raise ValueError("Missing shards")
        config = json.loads((folder / "config.json").read_text())
        if config["model_type"] != "qwen3_5" or "auto_map" in config:
            raise ValueError("Unexpected model configuration")
        index = json.loads((folder / "model.safetensors.index.json").read_text())
        if set(index["weight_map"].values()) != set(expected):
            raise ValueError("Unexpected shard names")
        # Use the tokenizer from the checksum-verified Kev release.
        for name in (
            "tokenizer.json",
            "tokenizer_config.json",
            "merges.txt",
            "vocab.json",
            "added_tokens.json",
            "special_tokens_map.json",
        ):
            if (adapter / name).is_file():
                shutil.copyfile(adapter / name, folder / name)
        folder.rename(dest)
    print("Offline cache ready", model)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("model", choices=MODELS)
    cli.add_argument("archive", type=Path)
    args = cli.parse_args()
    install(args.model, args.archive)
