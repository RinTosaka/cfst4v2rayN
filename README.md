## 项目简介

本工具用于把 CloudflareSpeedTest（简称 cfst）输出的优选 IP，批量克隆写入 v2rayN 的 `guiNDB.db` 节点数据库中，并在 `./output` 生成一份修改后的数据库文件，避免直接覆盖原文件。

## 依赖项目

- CloudflareSpeedTest（XIU2）：https://github.com/XIU2/CloudflareSpeedTest
- Releases 下载页：https://github.com/XIU2/CloudflareSpeedTest/releases

## 免责声明（请务必阅读）

- 本工具仅用于学习与自动化管理配置之目的。
- 使用本工具修改数据库可能导致配置丢失、节点不可用或软件异常；请务必先备份原始 `guiNDB.db`。
- 你需要自行确保使用行为符合当地法律法规与服务条款；因使用本工具产生的任何直接或间接后果由使用者自行承担。
- CloudflareSpeedTest、v2rayN 等第三方项目的版权与责任归其原作者所有，本工具与其无隶属/授权关系。

## 环境（uv）

本项目无第三方 Python 依赖，推荐使用 `uv` 管理环境。

- 直接运行：
  - `uv run python main.py`

可选：创建虚拟环境（不创建也能运行）：

- `uv venv`
- `uv run python main.py`

## 目录约定

- `./cfst/cfst.exe`：cfst 可执行文件（从 Releases 下载后解压到该目录，确保该文件存在）
- `./result/result.csv`：默认读取的 `result.csv` 路径（也可在交互中输入其它路径）
- `./records/`：会把“本次使用到的 result.csv”移动并按时间戳归档（用于留存记录）
- `./guiConfigs/guiNDB.db`：默认 v2rayN 数据库路径（也可在交互中输入其它路径）
- `./output/`：输出修改后的数据库文件（不会覆盖原始 db）

## 工作流程（你会看到的交互）

1. 选择 `result.csv` 来源：
   - 使用已有的 `result.csv`
   - 或运行 `cfst.exe` 自动生成
2. 获取到 `result.csv` 后，会移动到 `./records/result_YYYY_MM_DD_HH_MM_SS.csv` 归档
3. 解析该 CSV 的前 10 条“有效 IP 地址”（去重、过滤非法格式）
4. 输入 v2rayN 的 `guiNDB.db` 路径（默认 `./guiConfigs/guiNDB.db`）
5. 从数据库读取订阅组列表，让你按“序号”选择一个或多个订阅组
6. 对每个订阅组：
   - 读取该订阅组下的节点（`ProfileItem`）
   - 若有多条节点，让你选择哪条作为“模板节点”
   - 按优选 IP 克隆 10 条（或不足 10 条则按实际数量）
   - `remarks` 自动追加 `-clone01..10`，`address` 替换为优选 IP
7. 把结果保存到 `./output/guiNDB.db`（若已存在则追加时间戳）

## 使用步骤

1. 准备 cfst（两种方式任选其一）：
   - 已有 `result.csv`：把文件放好（默认 `./result/result.csv`）
   - 需要生成 `result.csv`：从 Releases 下载并解压到 `./cfst/`，确保 `./cfst/cfst.exe` 存在
2. 运行：`uv run python main.py`
3. 按提示完成路径输入、订阅组序号选择、模板节点选择
4. 在 `./output/` 获取输出数据库文件，把它替换回 v2rayN 使用（替换前请先备份）

## 常见问题

- 找不到 `cfst.exe`？
  - 推荐：在工具提示时选择“使用 curl 自动下载并解压”（会自动获取最新版本 tag 并下载 `cfst_windows_amd64.zip`）。
  - 或手动：去 Releases 下载对应压缩包并解压到你输入的目录，保证目录内存在 `cfst.exe`：
    - https://github.com/XIU2/CloudflareSpeedTest/releases
- 找不到订阅组或订阅组内没有节点？
  - 先在 v2rayN 中为该订阅组添加一条有效订阅并更新，确保该订阅组已经产生节点数据后再运行本工具。
