# 验收记录

| 检查 | 结果 |
|---|---|
| Python 3.12 独立环境运行 `make install-dev` 和 `pip check` | 安装完成，依赖检查通过 |
| `make test` | 83 项通过。Starlette TestClient 产生一条 AnyIO 弃用提示 |
| 四阶段离线集成 | Web 使用的执行器和 Snakemake 均通过。前两阶段使用固定产物，初筛和复筛调用实际 CLI |
| `make dry-run GENE=KRT14` | 四个业务阶段和汇总目标均可解析 |
| `make generate-contracts` | Schema 模型生成成功 |
| `node --check modules/webapp/webapp/static/app.js` | 通过 |
| 历史批次 API | 已验证重启恢复、旧格式读取、参数与日志查询、指定批次清理 |
| 浏览器截图 | Snap 的 geckodriver 无法初始化挂载命名空间，未获取截图 |
| Docker 构建与启动 | 本机 Docker API socket 权限不足，未完成 |
| 真实四阶段运行 | 本机缺少 FoldX、fpocket 和五份离线快照，未完成 |

离线测试覆盖失败停止、超时、产物损坏、输入校验失败和历史批次隔离。独立科学验证仍待开展。
