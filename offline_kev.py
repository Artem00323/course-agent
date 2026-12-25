"""Resolve the single pinned MLX base locally without a Hub file-list request."""

import os
from pathlib import Path

from kev import checkpoint, serve


def main():
    original = checkpoint.resolve_run

    def resolve(run):
        repo, _, revision = str(run).partition("@")
        if repo in ("Qwen/Qwen3.5-0.8B-Base", "Qwen/Qwen3.5-4B-Base") and revision:
            snapshot = (
                Path(os.environ["HF_HUB_CACHE"])
                / ("models--" + repo.replace("/", "--"))
                / "snapshots"
                / revision
            )
            if (snapshot / "config.json").is_file():
                return str(snapshot)
        return original(run)

    if os.getenv("HF_HUB_CACHE") and os.getenv("HF_HUB_OFFLINE") == "1":
        checkpoint.resolve_run = resolve
    if os.getenv("COURSE_KEV_BITS") == "4":
        import mlx.core as mx
        import mlx.nn as nn
        from kev.mlx_model import MLXDecisionModel

        original_init = MLXDecisionModel.__init__

        def init_quantized(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            # Apply weight-only quantization after merging LoRA, before serving.
            for layer in self.text.layers:
                nn.quantize(layer, bits=4, group_size=64)
                mx.eval(layer.parameters())
            nn.quantize(self.text, bits=4, group_size=64,
                        class_predicate=lambda path, layer: isinstance(layer, nn.Embedding))
            mx.eval(self.text.parameters())
            mx.clear_cache()

        MLXDecisionModel.__init__ = init_quantized
        MLXDecisionModel.dtype = property(lambda self: "mlx-affine-4bit")
    serve.main()


if __name__ == "__main__":
    main()
