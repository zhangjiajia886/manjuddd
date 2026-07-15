# 14-ddd-manju

Python 后端主导的 DDD 漫剧生产系统。

## 本地开发

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
uvicorn manju.interfaces.api.main:create_app --factory --reload
```

## 测试

```bash
pytest
```

## 模型 Smoke Test

先进入已安装依赖的环境：

```bash
source .venv/bin/activate
PYTHONPATH=src python tools/model_smoke_test.py tts
PYTHONPATH=src python tools/model_smoke_test.py image
PYTHONPATH=src python tools/model_smoke_test.py video
PYTHONPATH=src python tools/model_smoke_test.py all
```

脚本位置：`tools/model_smoke_test.py`

最小配置要求：

- TTS：
  - Fish：`FISH_API_KEY`，可选 `FISH_API_URL`、`FISH_DEFAULT_VOICE`
  - 或 SouthGrid：`SOUTHGRID_TTS_HOST`、`SOUTHGRID_TTS_MODEL`、`SOUTHGRID_TTS_API_KEY`、`SOUTHGRID_TTS_CUSTCODE`、`SOUTHGRID_TTS_COMPONENTCODE`
- 图片：
  - Bailian：`BAILIAN_API_KEY`，可选 `BAILIAN_IMAGE_MODEL`、`BAILIAN_DASHSCOPE_BASE`
  - Jimeng：`JIMENG_ENABLED=true`、`JIMENG_AK`、`JIMENG_SK`
  - 或 ComfyUI：`COMFYUI_ENABLED=true`、`COMFYUI_URL`、`COMFYUI_WORKFLOW_JSON`
- 视频：
  - ARK：`ARK_API_KEY`、`ARK_VIDEO_MODEL`，可选 `ARK_BASE_URL`
  - 当前仓库未实现百炼视频适配器，因此视频 smoke test 仅支持 ARK

说明：

- 该脚本会调用真实模型提供方接口，可能产生外部请求与费用。
- 返回 JSON 中 `ok=true` 表示该类模型最小探测通过。
- 若环境缺依赖，请先执行 `pip install -e '.[dev]'`。

## 配置

本地配置使用 `.env.local`，该文件不提交 Git。

DDD 环境必须使用独立的 MySQL 数据库、Redis DB 或 key 前缀、Milvus collection 前缀，避免污染 `13-nextgen-manju` 的运行数据。
