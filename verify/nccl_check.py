#!/usr/bin/env python3
"""NCCL all-reduce smoke test. Launch with torchrun, one process per GPU."""
import json
import os

import torch
import torch.distributed as dist


def main():
    rank = int(os.environ["RANK"])
    world = int(os.environ["WORLD_SIZE"])
    torch.cuda.set_device(int(os.environ["LOCAL_RANK"]))
    dist.init_process_group("nccl")

    x = torch.full((1024 * 1024,), float(rank + 1), device="cuda")
    dist.all_reduce(x)
    expected = world * (world + 1) / 2
    ok = bool(torch.allclose(x, torch.full_like(x, expected)))
    torch.cuda.synchronize()

    results = [None] * world
    dist.all_gather_object(results, {"rank": rank, "ok": ok})
    if rank == 0:
        print(json.dumps({"world_size": world, "expected": expected, "ranks": results}))
    dist.destroy_process_group()
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
