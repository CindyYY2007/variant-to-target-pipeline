# 四阶段流水线架构

```mermaid
flowchart LR
  W[Web] --> C[共享配置与批次记录]
  S[Snakemake] --> C
  C --> A[变异拉取]
  A --> B[结构建模]
  B --> D[靶点初筛]
  D --> E[靶点复筛]
```

模块以 CLI 和 JSON 文件路径连接。共享执行器在每阶段结束后校验退出码、产物 Schema、Manifest 引用和输入哈希。失败或超时会停止后续阶段。Web 与 Snakemake 通过输出根目录锁串行执行，服务启动会将已失去执行者的任务标为中断。
