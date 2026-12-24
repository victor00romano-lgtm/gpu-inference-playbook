## GPU time split under Nsight Systems

| Config | Replicas | GPU kernel time (s, all GPUs) | NCCL share | Compute share | Busiest / least busy replica |
|---|---|---|---|---|---|
| TP=1 | 1 | 42.50 | 0.0% | 100.0% | - |
| TP=2 | 1 | 50.42 | 19.1% | 80.9% | - |
| TP=4 | 1 | 66.53 | 36.1% | 63.9% | - |
| DP=1 | 1 | 41.00 | 0.0% | 100.0% | - |
| DP=2 | 2 | 47.65 | 0.0% | 100.0% | 1.00x |
| DP=4 | 4 | 67.70 | 0.0% | 100.0% | 1.09x |

Capture: 64 requests, concurrency 32, 512 in / 128 out, with Nsight on, so absolute speed is lower than in the benchmark tables. Only the split matters. NCCL time includes waiting for the other GPUs. For DP, a busiest/least-busy ratio near 1.00x means the load balancer spread the work evenly; with DP=1 there is nothing to compare.

### TP=1: top 5 kernels

| Share | Kernel |
|---|---|
| 60.2% | `kernel_unified_attention` |
| 13.1% | `turing_fp16_s1688gemm_fp16_256x64_ldg8_f2f_stages_32x1_tn` |
| 11.7% | `turing_fp16_s1688gemm_fp16_128x64_sliced1x2_ldg8_f2f_tn` |
| 11.6% | `turing_fp16_s1688gemm_fp16_256x128_ldg8_f2f_tn` |
| 0.7% | `triton_poi_fused_mul_silu_slice_1` |

### TP=2: top 5 kernels

| Share | Kernel |
|---|---|
| 45.5% | `kernel_unified_attention` |
| 17.4% | `ncclDevKernel_AllReduce_Sum_f16_RING_LL(ncclDevKernelArgsStorage<(unsigned long)4096>)` |
| 9.1% | `turing_fp16_s1688gemm_fp16_256x64_sliced1x2_ldg8_f2f_tn` |
| 9.0% | `turing_fp16_s1688gemm_fp16_256x128_ldg8_f2f_tn` |
| 7.3% | `turing_fp16_s1688gemm_fp16_128x64_sliced1x2_ldg8_f2f_tn` |

### TP=4: top 5 kernels

| Share | Kernel |
|---|---|
| 33.9% | `kernel_unified_attention` |
| 33.5% | `ncclDevKernel_AllReduce_Sum_f16_RING_LL(ncclDevKernelArgsStorage<(unsigned long)4096>)` |
| 10.7% | `turing_fp16_s1688gemm_fp16_128x64_sliced1x2_ldg8_f2f_tn` |
| 5.8% | `turing_fp16_s1688gemm_fp16_64x64_sliced1x4_ldg8_f2f_tn` |
| 5.7% | `turing_fp16_s1688gemm_fp16_256x128_ldg8_f2f_tn` |

### DP=1: top 5 kernels

| Share | Kernel |
|---|---|
| 60.3% | `kernel_unified_attention` |
| 13.6% | `turing_fp16_s1688gemm_fp16_256x64_ldg8_f2f_stages_32x1_tn` |
| 12.2% | `turing_fp16_s1688gemm_fp16_128x64_sliced1x2_ldg8_f2f_tn` |
| 10.5% | `turing_fp16_s1688gemm_fp16_256x128_ldg8_f2f_tn` |
| 0.7% | `turing_fp16_s1688gemm_fp16_128x128_ldg8_f2f_tn` |

### DP=2: top 5 kernels

| Share | Kernel |
|---|---|
| 49.8% | `kernel_unified_attention` |
| 38.2% | `void cutlass::Kernel2<cutlass_75_wmma_tensorop_f16_s161616gemm_f16_16x16_128x2_tn_align8>(T1::Params)` |
| 8.0% | `turing_fp16_s1688gemm_fp16_256x128_ldg8_f2f_tn` |
| 0.9% | `turing_fp16_s1688gemm_fp16_128x128_ldg8_f2f_tn` |
| 0.6% | `reduce_segments` |

### DP=4: top 5 kernels

| Share | Kernel |
|---|---|
| 52.7% | `void cutlass::Kernel2<cutlass_75_wmma_tensorop_f16_s161616gemm_f16_16x16_128x2_tn_align8>(T1::Params)` |
| 36.9% | `kernel_unified_attention` |
| 5.9% | `turing_fp16_s1688gemm_fp16_256x128_ldg8_f2f_tn` |
| 1.4% | `turing_fp16_s1688gemm_fp16_128x128_ldg8_f2f_tn` |
| 0.5% | `triton_poi_fused_mul_silu_slice_1` |

