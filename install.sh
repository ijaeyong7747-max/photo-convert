#!/bin/bash
cd /workspace
[ -d ComfyUI ] || git clone -q --depth 1 -b v0.50.0 https://github.com/comfyanonymous/ComfyUI.git ComfyUI || exit 1
git -C ComfyUI rev-parse HEAD
python3 -m pip freeze 2>/dev/null | grep -iE '^(torch|torchvision|torchaudio)==' > /root/pins.txt
python3 - <<'P' >> /root/pins.txt
import importlib.metadata as m,re
t=open('/root/pins.txt').read()
for p in('torch','torchvision','torchaudio'):
    if not re.search(rf'^{p}==',t,re.M):
        try: print(f'{p}=={m.version(p)}')
        except Exception: pass
P
cat /root/pins.txt
export PIP_BREAK_SYSTEM_PACKAGES=1 PIP_ROOT_USER_ACTION=ignore
python3 -m pip install -q uv
U="python3 -m uv pip install --system --break-system-packages -c /root/pins.txt"
$U -r ComfyUI/requirements.txt gguf sentencepiece protobuf segment-anything scikit-image piexif opencv-python-headless scipy dill matplotlib color-matcher mss "ultralytics>=8.3.162" huggingface_hub filelock python-dateutil "mediapipe>=0.8.0" omegaconf addict yacs trimesh rtree albumentations scikit-learn pywavelets onnxruntime
echo "pip exit $?"
python3 -c "import torch,torchvision,cv2;print(torch.__version__,torchvision.__version__,torch.cuda.is_available(),cv2.__version__)"
echo done > /root/install.done
