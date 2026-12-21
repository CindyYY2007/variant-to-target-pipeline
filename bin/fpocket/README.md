# fpocket 二进制接入

`target_assessment` 的 `pocket` assessor 用 fpocket 做结构口袋检测 + 可成药性打分。

## 编译安装（Linux）

```bash
git clone --depth 1 https://github.com/Discngine/fpocket.git
cd fpocket
make
# 产物在 bin/fpocket、bin/dpocket、bin/tpocket、bin/mdpocket
```

把 `bin/fpocket`（和 `bin/dpocket`）拷贝到本目录：

```bash
cp fpocket/bin/fpocket bin/fpocket/   # 本项目根目录下执行
```

依赖：`gcc` / `make`（源码编译），无需额外库（molfile 插件静态链接）。

## 说明

- fpocket 为 GPL 开源（非学术许可，可自由使用）。
- 二进制不提交到 git（`.gitignore` 已忽略 `bin/fpocket/*`），需在目标机器上自行编译。
- `pocket` assessor 会自动定位 `bin/fpocket/fpocket`；若放在 PATH 里也可直接找到。
