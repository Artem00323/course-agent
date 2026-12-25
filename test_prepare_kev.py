"""Small synthetic archives for the offline loader. No model downloads."""

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_kev


class OfflineBaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = "kev-0.8b"
        self.shard = "model.safetensors-00001-of-00001.safetensors"
        self.data = b"example"
        self.files = {
            "config.json": b'{"model_type":"qwen3_5"}',
            "model.safetensors.index.json": json.dumps(
                {"weight_map": {"a": self.shard}}
            ).encode(),
            self.shard: self.data,
            "unsafe.py": b"not a model file",
        }
        adapter = self.root / "weights" / self.key
        adapter.mkdir(parents=True)
        for name in ("head.pt", "tokenizer.json", "tokenizer_config.json"):
            (adapter / name).write_bytes(b"fixture")

    def install(self):
        path = self.root / "input.tgz"
        with tarfile.open(path, "w:gz") as tg:
            for name, data in self.files.items():
                member = tarfile.TarInfo("subfolder/" + name)
                member.size = len(data)
                tg.addfile(member, io.BytesIO(data))
        pins = {self.key: ("0.8", "test", [hashlib.sha256(self.data).hexdigest()])}
        with (
            patch.object(prepare_kev, "ROOT", self.root),
            patch.object(prepare_kev, "MODELS", pins),
            patch("builtins.print"),
        ):
            prepare_kev.install(self.key, path)

    def test_allowed_files(self):
        self.install()
        files = {f.name for f in (self.root / "hub").rglob("*") if f.is_file()}
        self.assertIn(self.shard, files)
        self.assertNotIn("unsafe.py", files)

    def test_corrupted_tensor(self):
        self.files[self.shard] = b"changed"
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.install()
        self.assertFalse(list((self.root / "hub").rglob(self.shard)))

    def test_wrong_index(self):
        self.files["model.safetensors.index.json"] = b'{"weight_map":{"a":"other"}}'
        with self.assertRaisesRegex(ValueError, "shard names"):
            self.install()
