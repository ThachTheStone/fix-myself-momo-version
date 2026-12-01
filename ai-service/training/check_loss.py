"""Check optimized assistant-only loss against full causal loss and gradient."""

import torch
import torch.nn.functional as F


def main() -> None:
    torch.manual_seed(42)
    logits = torch.randn(1, 100, 32, requires_grad=True)
    labels = torch.randint(0, 32, (1, 100))
    labels[:, :85] = -100
    answer = 15
    full = F.cross_entropy(logits[:, :-1, :].reshape(-1, 32), labels[:, 1:].reshape(-1))
    optimized = F.cross_entropy(
        logits[:, -(answer + 1) : -1, :].reshape(-1, 32), labels[:, -answer:].reshape(-1)
    )
    assert torch.allclose(full, optimized)
    grad_full = torch.autograd.grad(full, logits, retain_graph=True)[0]
    grad_optimized = torch.autograd.grad(optimized, logits)[0]
    assert torch.equal(grad_full, grad_optimized)
    print("Masked loss and gradients match.")


if __name__ == "__main__":
    main()
