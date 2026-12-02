"""Check that detached-prefix caching preserves suffix logits and gradients."""

import torch
from transformers import Qwen2Config, Qwen2ForCausalLM


def main() -> None:
    torch.manual_seed(42)
    config = Qwen2Config(
        vocab_size=64,
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=2,
        max_position_embeddings=128,
    )
    model = Qwen2ForCausalLM(config)
    model.eval()
    ids = torch.randint(0, 64, (1, 32))
    with torch.no_grad():
        reference = model(input_ids=ids, use_cache=False, logits_to_keep=8).logits
        past = None
        for start in range(0, 20, 7):
            past = model(
                input_ids=ids[:, start : min(start + 7, 20)],
                past_key_values=past,
                use_cache=True,
                logits_to_keep=1,
            ).past_key_values
        cached = model(
            input_ids=ids[:, 20:], past_key_values=past, use_cache=False, logits_to_keep=8
        ).logits
    torch.testing.assert_close(reference, cached, rtol=1e-4, atol=1e-5)
    with torch.no_grad():
        past = model(input_ids=ids[:, :20], use_cache=True, logits_to_keep=1).past_key_values
    model.train()
    logits = model(
        input_ids=ids[:, 20:], past_key_values=past, use_cache=False, logits_to_keep=8
    ).logits
    assert logits.requires_grad
    logits.square().mean().backward()
    assert any(
        parameter.grad is not None and torch.isfinite(parameter.grad).all()
        for parameter in model.parameters()
    )
    print("Cached suffix logits match; suffix gradients are finite.")


if __name__ == "__main__":
    main()
