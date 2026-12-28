#!/bin/bash
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq git aria2 curl ca-certificates libgl1 libglib2.0-0 >/root/apt.log 2>&1; echo "apt $?" >> /root/apt.done
M=/workspace/ComfyUI-models; mkdir -p $M/{diffusion_models,clip,vae,model_patches,loras,ultralytics/bbox,sams}
H=https://huggingface.co
cat > /root/dl.txt <<L
$H/unsloth/Qwen-Image-2512-GGUF/resolve/main/qwen-image-2512-Q4_K_M.gguf
  dir=$M/diffusion_models
  out=qwen-image-2512-Q4_K_M.gguf
$H/jayn7/Z-Image-Turbo-GGUF/resolve/main/z_image_turbo-Q4_K_M.gguf
  dir=$M/diffusion_models
  out=z_image_turbo-Q4_K_M.gguf
$H/unsloth/Qwen2.5-VL-7B-Instruct-GGUF/resolve/main/Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf
  dir=$M/clip
  out=Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf
$H/worstplayer/Z-Image_Qwen_3_4b_text_encoder_GGUF/resolve/main/Qwen_3_4b-imatrix-IQ4_XS.gguf
  dir=$M/clip
  out=Qwen_3_4b-imatrix-IQ4_XS.gguf
$H/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/vae/qwen_image_vae.safetensors
  dir=$M/vae
  out=qwen_image_vae.safetensors
$H/Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors
  dir=$M/vae
  out=ae.safetensors
$H/Comfy-Org/Qwen-Image-DiffSynth-ControlNets/resolve/main/split_files/model_patches/qwen_image_canny_diffsynth_controlnet.safetensors
  dir=$M/model_patches
  out=qwen_image_canny_diffsynth_controlnet.safetensors
$H/lightx2v/Qwen-Image-2512-Lightning/resolve/main/Qwen-Image-2512-Lightning-4steps-V1.0-fp32.safetensors
  dir=$M/loras
  out=Qwen-Image-2512-Lightning-4steps-V1.0-fp32.safetensors
$H/Bingsu/adetailer/resolve/main/face_yolov8n.pt
  dir=$M/ultralytics/bbox
  out=yolov8n-face.pt
https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth
  dir=$M/sams
  out=sam_vit_b_01ec64.pth
L
aria2c -i /root/dl.txt -j 5 -x 8 -s 8 -k 20M -c --file-allocation=none --console-log-level=warn --summary-interval=20 --max-tries=8 --retry-wait=3 > /root/dl.log 2>&1
echo "aria2 exit $?" > /root/dl.done
