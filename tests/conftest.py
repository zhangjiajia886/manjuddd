"""pytest 全局配置：强制媒体后端为 fake，隔离单元/集成测试。

「一切以真实为主」原则下 dev/prod 默认 media_backend=real（走真实网关 + ffmpeg），
但测试不应触碰外部服务或写磁盘媒体，故在导入 Settings 前置 MEDIA_BACKEND=fake，
使合成链路注入 FakeMediaGateway（产出确定性 fake://，不落字节）。
"""
import os

os.environ.setdefault("MEDIA_BACKEND", "fake")
