#!/usr/bin/env python3
"""Minimal Prometheus exporter for NVIDIA GPUs, built on NVML.

Reference implementation to keep the playbook self-contained. For a fleet,
replace it with NVIDIA DCGM exporter.
"""
import argparse
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

import pynvml


def _text(value):
    return value.decode() if isinstance(value, bytes) else str(value)


def collect():
    lines = []

    def emit(name, help_text, kind, samples):
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} {kind}")
        lines.extend(samples)

    util, mem_used, mem_total, temp, power = [], [], [], [], []
    up = 1
    try:
        pynvml.nvmlInit()
        count = pynvml.nvmlDeviceGetCount()
        for i in range(count):
            h = pynvml.nvmlDeviceGetHandleByIndex(i)
            labels = (
                f'gpu="{i}",uuid="{_text(pynvml.nvmlDeviceGetUUID(h))}",'
                f'name="{_text(pynvml.nvmlDeviceGetName(h))}"'
            )
            rates = pynvml.nvmlDeviceGetUtilizationRates(h)
            mem = pynvml.nvmlDeviceGetMemoryInfo(h)
            util.append(f"gpu_utilization_percent{{{labels}}} {rates.gpu}")
            mem_used.append(f"gpu_memory_used_bytes{{{labels}}} {mem.used}")
            mem_total.append(f"gpu_memory_total_bytes{{{labels}}} {mem.total}")
            temp.append(
                f"gpu_temperature_celsius{{{labels}}} "
                f"{pynvml.nvmlDeviceGetTemperature(h, pynvml.NVML_TEMPERATURE_GPU)}"
            )
            power.append(
                f"gpu_power_watts{{{labels}}} "
                f"{pynvml.nvmlDeviceGetPowerUsage(h) / 1000.0}"
            )
        pynvml.nvmlShutdown()
    except pynvml.NVMLError as exc:
        print(f"NVML error: {exc}", file=sys.stderr)
        up = 0

    emit("gpu_exporter_up", "1 if NVML could be read", "gauge", [f"gpu_exporter_up {up}"])
    emit("gpu_utilization_percent", "GPU core utilization", "gauge", util)
    emit("gpu_memory_used_bytes", "GPU memory in use", "gauge", mem_used)
    emit("gpu_memory_total_bytes", "GPU memory capacity", "gauge", mem_total)
    emit("gpu_temperature_celsius", "GPU temperature", "gauge", temp)
    emit("gpu_power_watts", "GPU power draw", "gauge", power)
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path != "/metrics":
            self.send_response(404)
            self.end_headers()
            return
        body = collect().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9835)
    args = parser.parse_args()
    HTTPServer((args.host, args.port), Handler).serve_forever()
