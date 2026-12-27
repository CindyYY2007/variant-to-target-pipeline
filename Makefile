.PHONY: help generate-contracts install install-dev check-env web pipeline dry-run test clean clear-results

PYTHON ?= python3
GENE ?=
MODULES = contracts/python modules/variant_fetcher modules/structure_modeling modules/target_validation modules/target_assessment modules/webapp modules/virtual_screening modules/reporting

help: ## 显示可用目标
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort

generate-contracts: ## 根据 Schema 生成模型
	$(PYTHON) -m datamodel_code_generator --input schemas/ --input-file-type jsonschema --output contracts/python/contracts/models --output-model-type pydantic_v2.BaseModel

install: ## 同一事务安装本地包及工作流
	$(PYTHON) -m pip install -c constraints.txt $(addprefix -e ,$(MODULES)) snakemake

install-dev: install ## 加装测试与生成工具
	$(PYTHON) -m pip install -c constraints.txt pytest httpx datamodel-code-generator

check-env: ## 检查配置、CLI 和外部工具
	$(PYTHON) -m contracts.cli check

web: ## 启动本机单用户服务
	$(PYTHON) -m webapp

pipeline dry-run: ## 创建实验或预演依赖图，支持 GENE=KRT14
	$(PYTHON) -m contracts.cli $@ --gene "$(GENE)"

test: ## 离线回归测试
	PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 $(PYTHON) -m pytest -q

clean: ## 仅清理测试缓存
	rm -rf .pytest_cache

clear-results: ## 通过本地服务清理明确指定的基因和批次
	@test -n "$(GENE)" && test -n "$(EXECUTION_ID)" || (echo '需要 GENE 和 EXECUTION_ID'; exit 1)
	curl -fsS -X POST -G --data-urlencode "scope=run" --data-urlencode "gene=$(GENE)" --data-urlencode "execution_id=$(EXECUTION_ID)" http://127.0.0.1:8000/api/clear
