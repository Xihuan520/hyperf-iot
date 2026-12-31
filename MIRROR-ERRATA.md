# hyperf-iot 镜像复核与补抓说明（ERRATA）

- 生成时间：2027-01-01（CST）
- 上游：https://github.com/bufanyun/hyperf-iot
- 镜像：https://github.com/Xihuan520/hyperf-iot
- 首个归档 Release：<https://github.com/Xihuan520/hyperf-iot/releases/tag/archive-20270101-014219>
- 原始上游提交（归档标签指向）：`407a4e269552d16efeda1862eaac5d3b47cb0529`

本文件是对首次自动镜像的**补充说明**，不删除、不覆盖首次 Release 中的任何文件；
首次生成的 `VERIFY.json` 与 `SHA256SUMS*.txt` 原样保留，独立复核结果见
`VERIFY-RECHECK.json`。

## 1. 关于首次 VERIFY 的两个“不一致”

1. `refs/heads/pr/1`、`refs/heads/pr/1-merge` 出现在“远端额外引用”：
   这是 GitHub 不允许直接推送 `refs/pull/*` 的**预期映射分支**，分别对应 PR #1 的
   head 与 merge 引用。独立复核确认其 SHA 与上游 `refs/pull/1/head`、
   `refs/pull/1/merge` **完全一致**。
2. 镜像后 `master` 比原始提交多一个纯文档归档提交（`0b5f2d2`），
   原始代码历史未被改写；原始 SHA 同时保存在归档标签 `archive-20270101-014219`、
   全量 bundle 与源码快照中。`mirror/archive` 为归档元数据分支，同样是预期分支。

## 2. Release 资产哈希

首次脚本内置下载器在当前 `gh 2.4.0` 下因 `release download --clobber`
参数不被支持而未下载成功（资产本身已上传且大小一致）。随后使用独立下载器
重新下载全部 10 个资产并校验：

- 初始清单 `SHA256SUMS.txt`：4 个核心文件全部 **OK**。
- 最终清单 `SHA256SUMS-FINAL.txt`：4 个收尾文件全部 **OK**。
- 全量 bundle `git bundle verify` 通过。

## 3. 附件抓取结果

- 源码/Wiki/Issue/PR 元数据中共提取 URL 1387 条；GitHub 托管候选 1 个。
- 该候选
  `https://github.com/composer/composer/releases/download/$...`
  是 `Dockerfile` 里的 **shell 版本变量模板**，不是真实附件，404 属预期，
  已保留失败记录。
- 第三方直链媒体第一轮成功 123 个；其中 134 个失败是因为 URL 含中文文件名、
  未做百分号编码。修复编码后补抓 **116 个**（均为直接编码下载）。
- 最终本地保存第三方媒体 **239 个**，约 4.2 MiB，见
  `metadata/attachments/external-files/`，逐 URL 结果见
  `external-manifest.json` 与 `external-retry-manifest.json`。
- 仍有 **34 个**无法取得：
  - 23 个为上游自建 OSS/电信 CDN 的历史图片，源站已 404，
    Wayback Machine 也无可用快照；
  - 11 个是从 JS 代码片段中误提取的畸形 URL（例如把
    `[a+"//host/..."]` 当成链接），并非真实资源。
  这些均保留 HTTP 状态、错误信息与来源文件，未用第三方无关文件冒充。

## 4. Wiki / Pages / 仓库设置

- 上游 Wiki 未初始化（`*.wiki.git` 不可访问），无页面可复制；
  采集过程记录在 `metadata/wiki/`。
- 上游启用了 GitHub Pages（`gh-pages` 分支）。镜像已启用 Pages：
  <https://xihuan520.github.io/hyperf-iot/>
- 已同步上游 topics、主页与描述；默认分支为 `master`。
- 上游无 Release、无标签、无 Actions 运行；这些“0 项”均来自 GitHub API，
  不是漏采。

## 5. 复跑与恢复

```bash
# 幂等重跑（已有引用只快进/新增；PR 分叉会保留旧 SHA；不 force、不 prune、不删资产）
RUN_ID=manual-$(date +%Y%m%d-%H%M%S) \
  bash /home/user/mirror-batch-20270101/bin/run-one.sh bufanyun hyperf-iot "$RUN_ID"

# 校验 Release 资产
mkdir -p /tmp/hf && cd /tmp/hf
gh release download archive-20270101-014219 --repo Xihuan520/hyperf-iot
sha256sum -c SHA256SUMS.txt
sha256sum -c SHA256SUMS-FINAL.txt
git bundle verify hyperf-iot-all-refs-*.bundle
```

归档脚本与采集器保存在本仓库 `mirror/scripts/`（`mirror/archive` 分支），
以及云主机 `/home/user/mirror-batch-20270101/bin/`。
