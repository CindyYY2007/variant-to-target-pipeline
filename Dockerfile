# 基础运行环境（框架占位）
# TODO: 固化 Python 版本与核心依赖（poetry / pip install -e 各子项目）
FROM python:3.10-slim

ENV PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY . /app

RUN pip install --upgrade pip

CMD ["bash"]
