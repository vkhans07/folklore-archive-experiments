"""Check BF16 CUDA kernels on each GPU, or a two-rank NCCL all-reduce."""
import argparse
import json
import os
from datetime import timedelta
from pathlib import Path

import torch
import torch.distributed as dist


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--distributed", action="store_true")
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable")
    results = []
    if args.distributed:
        rank = int(os.environ["LOCAL_RANK"])
        torch.cuda.set_device(rank)
        dist.init_process_group("nccl", timeout=timedelta(seconds=45), device_id=torch.device("cuda", rank))
        try:
            value = torch.tensor([dist.get_rank() + 1.0], device=f"cuda:{rank}")
            dist.all_reduce(value)
            expected = dist.get_world_size() * (dist.get_world_size() + 1) / 2
            if value.item() != expected:
                raise RuntimeError("NCCL all-reduce returned wrong value")
            if dist.get_rank() == 0:
                report = {"status": "passed", "backend": "nccl", "world_size": dist.get_world_size(),
                          "all_reduce_sum": value.item(), "torch": torch.__version__, "cuda": torch.version.cuda}
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(report, indent=2) + "\n")
                print(json.dumps(report))
        finally:
            dist.destroy_process_group()
        return
    for index in range(torch.cuda.device_count()):
        with torch.cuda.device(index):
            if not torch.cuda.is_bf16_supported():
                raise RuntimeError(f"GPU {index} lacks BF16 support")
            matrix = torch.ones((64, 64), device=f"cuda:{index}", dtype=torch.bfloat16)
            product = matrix @ matrix
            torch.cuda.synchronize(index)
            if not torch.all(product == 64).item():
                raise RuntimeError("CUDA matrix multiplication returned wrong values")
            prop = torch.cuda.get_device_properties(index)
            results.append({"index": index, "name": prop.name, "total_memory_mib": prop.total_memory / 1024 ** 2,
                            "compute_capability": list(torch.cuda.get_device_capability(index)), "bf16_matmul": "passed"})
    report = {"status": "passed", "torch": torch.__version__, "cuda": torch.version.cuda, "gpus": results}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
