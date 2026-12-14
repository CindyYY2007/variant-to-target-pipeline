# 统一入口：schema 代码生成、安装、测试（框架占位）
.PHONY: help generate-contracts install test clean

PYTHON ?= python3

help: ## 显示可用目标
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort

generate-contracts: ## 从 schemas/ 生成 Pydantic 代码到 contracts/python/contracts/models
	$(PYTHON) -m datamodel_code_generator \
	  --input schemas/ \
	  --input-file-type jsonschema \
	  --output contracts/python/contracts/models

install: ## 安装共享契约包与各模块（可编辑模式）
	$(PYTHON) -m pip install -e contracts/python
	$(PYTHON) -m pip install -e modules/variant_fetcher
	$(PYTHON) -m pip install -e modules/target_validation
	$(PYTHON) -m pip install -e modules/structure_modeling
	$(PYTHON) -m pip install -e modules/target_assessment
	$(PYTHON) -m pip install -e modules/virtual_screening
	$(PYTHON) -m pip install -e modules/reporting
	$(PYTHON) -m pip install -e modules/webapp

test: ## 运行测试
	pytest

clean: ## 清理运行时产物
	rm -rf outputs/* .snakemake
