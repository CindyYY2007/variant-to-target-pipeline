# FoldX 二进制接入说明

`structure_modeling` 的打分引擎默认使用 **FoldX**（学术许可软件）。FoldX 无法自动下载，
需要你手动获取后放入本目录。

## 下载与放置

1. 打开 <https://foldxsuite.crg.eu/>，用**机构邮箱注册学术账号**（Register）。
2. 登录后进入 Academic download 页（<https://foldxsuite.crg.eu/academic-license-info>）。
3. 下载 **Linux 版 FoldX 5.x** 压缩包并解压，得到两个文件：
   - `foldx` —— 可执行文件
   - `rotabase.txt` —— 力场参数文件
4. 将两者放入本目录（`bin/foldx/`），并给二进制加执行权限：

   ```bash
   chmod +x bin/foldx/foldx
   ```

   最终结构：

   ```text
   bin/foldx/
   ├── README.md      # 本文件（纳入 git）
   ├── foldx          # 可执行文件（git 忽略）
   └── rotabase.txt   # 力场参数（git 忽略）
   ```

## 二进制查找顺序

`structure_modeling` 会按以下顺序定位 FoldX 可执行文件：

1. CLI 参数 `--foldx-binary <path>`（显式指定）
2. 环境变量 `FOLDX_BINARY`
3. `bin/foldx/foldx`（本目录）
4. `foldx`（依赖 PATH）

放入本目录后无需任何配置即可被自动找到。
