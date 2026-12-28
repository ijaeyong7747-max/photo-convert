#!/bin/bash
cd /workspace/ComfyUI || exit 1
for i in $(seq 1 90); do [ -f /root/nodes.done ] && break; sleep 1; done
[ -f /root/nodes.done ] || { echo "nodes not ready"; du -sm /workspace/nodes2; exit 2; }
for d in /workspace/nodes2/*/; do n=$(basename "$d"); [ -e custom_nodes/$n ] || mv "$d" custom_nodes/$n; done
ls custom_nodes
nohup setsid python3 main.py --listen 127.0.0.1 --port 8188 </dev/null >/root/comfy.log 2>&1 &
for i in $(seq 1 60); do curl -sf -m 2 127.0.0.1:8188/system_stats >/dev/null && { echo "up ${i}s"; break; }; sleep 1; done
grep -nE "IMPORT FAILED|Import times|Cannot import|Error|Total VRAM|Device:" /root/comfy.log | cut -c1-200 | head -20
python3 -m pip list 2>/dev/null | grep -iE "^(torch|torchvision|onnxruntime|ultralytics|gguf|transformers) "
