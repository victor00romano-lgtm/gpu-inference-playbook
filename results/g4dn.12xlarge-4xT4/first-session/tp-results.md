# Benchmark: Qwen3-4B on 4x T4 (g4dn.12xlarge), tensor parallel 1 / 2 / 4

Measured with `benchmark.yml` (`vllm bench serve`), one run per cell.

- Host: AWS g4dn.12xlarge, 4x NVIDIA T4 16 GB (PCIe, no NVLink), Ubuntu 24.04, driver 580
- Software: vLLM 0.35.0, model Qwen/Qwen3-4B in fp16 (`--dtype half`, T4 has no bf16)
- Server: `--gpu-memory-utilization 0.90`, `--max-model-len 8192`
- Load: random dataset, 512 input tokens, 128 output tokens; 24 / 64 / 192 prompts at concurrency 1 / 8 / 32

| Concurrency | TP | Completed | Output tok/s | Req/s | TTFT median ms | TTFT p99 ms | TPOT median ms | TPOT p99 ms |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | 24 | 26.2 | 0.2 | 249.7 | 255.7 | 37.0 | 37.0 |
| 1 | 2 | 24 | 45.1 | 0.4 | 180.5 | 183.8 | 21.2 | 21.5 |
| 1 | 4 | 24 | 73.2 | 0.6 | 130.1 | 131.6 | 12.9 | 13.4 |
| 8 | 1 | 64 | 125.3 | 1.0 | 1044.4 | 1970.5 | 55.3 | 66.1 |
| 8 | 2 | 64 | 209.6 | 1.6 | 724.5 | 1346.7 | 32.1 | 39.7 |
| 8 | 4 | 64 | 340.8 | 2.7 | 500.6 | 940.8 | 19.2 | 24.5 |
| 32 | 1 | 192 | 188.6 | 1.5 | 2960.0 | 8016.1 | 147.0 | 166.0 |
| 32 | 2 | 192 | 346.1 | 2.7 | 1617.5 | 5190.7 | 86.7 | 100.9 |
| 32 | 4 | 192 | 540.0 | 4.2 | 1114.4 | 3602.0 | 55.3 | 65.1 |

## Speed-up over TP=1 (output tokens/s)

| Concurrency | TP=2 | TP=4 |
|---|---|---|
| 1 | 1.72x | 2.79x |
| 8 | 1.67x | 2.72x |
| 32 | 1.84x | 2.86x |

## Reading the numbers

- TP=4 gives about 2.7-2.9x the throughput of TP=1 and cuts per-token latency (TPOT) from 37 ms to 12.9 ms
  at concurrency 1. That is roughly 70% scaling efficiency on 4 GPUs without NVLink.
- Each T4 has about 320 GB/s of memory bandwidth, and a 4B fp16 model is about 8 GB of weights, so decoding
  is memory-bound. Splitting the weights across GPUs helps even over PCIe. This is an interpretation, not a
  separate measurement.
- Time to first token at concurrency 32 is mostly queueing (2.9 s median at TP=1 vs 1.1 s at TP=4).
- Not measured: data parallel (4 independent replicas), pipeline parallel, other models, repeated runs or
  variance. With 24 requests at concurrency 1, small differences are not meaningful.
